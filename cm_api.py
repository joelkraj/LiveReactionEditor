"""
Content Manager API — CLI entry point for content management operations.

Spawned by Tauri as needed (same pattern as sf_batch_api.py).
Emits JSON lines to stdout for Tauri to capture.

Commands:
  scan              — Scan directories for new content
  list_content      — List inventory with optional filters
  list_accounts     — List configured accounts
  add_account       — Add a new YouTube account
  delete_account    — Delete an account
  delete_content    — Delete a content item
  get_content       — Get a single content item by ID
  stats             — Get inventory statistics
"""

import argparse
import json
import logging
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

# Load .env from project root
_env_path = Path(__file__).parent / ".env"
if _env_path.exists():
    with open(_env_path) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, _, value = line.partition("=")
                os.environ.setdefault(key.strip(), value.strip())

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(name)s %(levelname)s %(message)s",
    stream=sys.stderr,
)
log = logging.getLogger(__name__)


def _emit(data: dict):
    """Print a JSON result line to stdout."""
    print(json.dumps(data, default=str), flush=True)


def _get_db(workspace_path: str):
    from core.content_manager.db import CMDatabase
    db_path = str(Path(workspace_path) / "lre.db")
    return CMDatabase(db_path)


# ---------------------------------------------------------------------------
# Core logic (_do_* functions) — return result dicts, no stdout.
# Used by both cmd_* wrappers (CLI) and strategist action executor.
# ---------------------------------------------------------------------------

def _do_scan(db, workspace_path: str) -> dict:
    from core.content_manager.scanner import scan_directories
    new_count = scan_directories(db, workspace_path)
    return {
        "success": True, "command": "scan",
        "new_items": new_count, "total_items": len(db.get_all_content()),
    }


def _do_classify(db, content_id: str) -> dict:
    from core.content_manager.classifier import classify_content
    item = db.get_content(content_id)
    if not item:
        return {"success": False, "error": f"Content {content_id} not found"}
    if item["status"] not in ("scanned", "classified"):
        return {"success": False, "error": f"Content {content_id} status is '{item['status']}', expected 'scanned'"}

    result = classify_content(
        video_path=item["file_path"],
        content_type=item["type"],
        duration=item.get("duration_seconds", 0) or 0,
    )
    if not result:
        db.update_content(content_id, error_message="Classification failed")
        return {"success": False, "error": "Classification failed (check logs)"}

    result.pop("_frames", None)
    result.pop("_audio_clips", None)
    transcript = result.pop("transcript", "")
    db.update_content(
        content_id, status="classified",
        transcript=transcript, classification=json.dumps(result),
    )
    return {"success": True, "command": "classify", "content_id": content_id, "classification": result}


def _do_classify_all(db) -> dict:
    from core.content_manager.classifier import classify_content
    items = db.get_unclassified_content()
    if not items:
        return {"success": True, "command": "classify_all", "classified": 0, "total": 0}

    classified = 0
    failed = 0
    for item in items:
        result = classify_content(
            video_path=item["file_path"],
            content_type=item["type"],
            duration=item.get("duration_seconds", 0) or 0,
        )
        if result:
            result.pop("_frames", None)
            result.pop("_audio_clips", None)
            transcript = result.pop("transcript", "")
            db.update_content(
                item["id"], status="classified",
                transcript=transcript, classification=json.dumps(result),
            )
            classified += 1
        else:
            db.update_content(item["id"], error_message="Classification failed")
            failed += 1

    return {"success": True, "command": "classify_all", "classified": classified, "failed": failed, "total": len(items)}


def _do_generate_metadata(db, content_id: str) -> dict:
    from core.content_manager.metadata import generate_metadata, rename_content_file
    from core.content_manager.classifier import _extract_frames, _extract_audio_base64

    item = db.get_content(content_id)
    if not item:
        return {"success": False, "error": f"Content {content_id} not found"}
    if not item.get("classification"):
        return {"success": False, "error": f"Content {content_id} not classified yet"}

    classification = json.loads(item["classification"])
    transcript = item.get("transcript", "")
    frames = _extract_frames(item["file_path"], count=5, width=768)
    audio_clips = []
    if item["type"] == "short":
        audio_clips = _extract_audio_base64(item["file_path"])

    metadata = generate_metadata(
        content_type=item["type"],
        duration=item.get("duration_seconds", 0) or 0,
        classification=classification, transcript=transcript,
        frames=frames if frames else None,
        audio_clips=audio_clips if audio_clips else None,
    )
    if not metadata:
        return {"success": False, "error": "Metadata generation failed (check logs)"}

    db.update_content(content_id, metadata=json.dumps(metadata))
    renamed = None
    new_path = rename_content_file(item["file_path"], metadata)
    if new_path:
        db.update_content(content_id, file_path=new_path, file_name=Path(new_path).name)
        renamed = Path(new_path).name

    return {"success": True, "command": "generate_metadata", "content_id": content_id, "metadata": metadata, "renamed_to": renamed}


def _do_schedule(db, content_id: str, account_id: str = None, scheduled_at: str = None) -> dict:
    from core.content_manager.scheduler import schedule_content
    result = schedule_content(db, content_id, account_id, scheduled_at)
    if not result:
        return {"success": False, "error": f"Failed to schedule content {content_id}"}
    return {"success": True, "command": "schedule", "content_id": content_id, "result": result}


def _do_reschedule(db, content_id: str, scheduled_at: str) -> dict:
    item = db.get_content(content_id)
    if not item:
        return {"success": False, "error": f"Content {content_id} not found"}

    if item["status"] == "uploading":
        # Cancel any pending/queued upload job before rescheduling
        jobs = db.get_upload_jobs()
        for j in jobs:
            if j["content_id"] == content_id and j["status"] in ("queued", "running"):
                db.update_upload_job(j["id"], status="cancelled")
                log.info("Cancelled upload job %s to allow reschedule", j["id"])
        db.update_content(content_id, status="scheduled", scheduled_at=scheduled_at)
        return {"success": True, "command": "reschedule", "content_id": content_id,
                "scheduled_at": scheduled_at, "note": "Cancelled pending upload and rescheduled"}

    if item["status"] not in ("scheduled",):
        return {"success": False, "error": f"Content {content_id} status is '{item['status']}', expected 'scheduled' or 'uploading'"}

    db.update_content(content_id, scheduled_at=scheduled_at)
    return {"success": True, "command": "reschedule", "content_id": content_id, "scheduled_at": scheduled_at}


def _do_upload_now(db, content_id: str) -> dict:
    from datetime import datetime, timezone
    item = db.get_content(content_id)
    if not item:
        return {"success": False, "error": f"Content {content_id} not found"}
    if item["status"] not in ("scheduled", "classified"):
        return {"success": False, "error": f"Content {content_id} status is '{item['status']}', cannot upload"}
    if not item.get("account_id"):
        return {"success": False, "error": f"Content {content_id} has no account assigned"}

    existing_jobs = db.get_upload_jobs()
    for j in existing_jobs:
        if j["content_id"] == content_id and j["status"] not in ("failed", "done"):
            return {"success": False, "error": f"Content {content_id} already has an active upload job"}

    now = datetime.now(timezone.utc).isoformat()
    db.update_content(content_id, scheduled_at=now, status="uploading")
    job_id = db.create_upload_job(content_id, item["account_id"])
    return {"success": True, "command": "upload_now", "content_id": content_id, "job_id": job_id}


def _do_reassign(db, content_id: str, account_id: str) -> dict:
    item = db.get_content(content_id)
    if not item:
        return {"success": False, "error": f"Content {content_id} not found"}
    account = db.get_account(account_id)
    if not account:
        return {"success": False, "error": f"Account {account_id} not found"}
    db.update_content(content_id, account_id=account_id)
    return {"success": True, "command": "reassign", "content_id": content_id, "account_id": account_id}


def _do_generate_thumbnail(db, content_id: str, workspace_path: str = "") -> dict:
    from core.content_manager.thumbnail_generator import generate_thumbnails
    item = db.get_content(content_id)
    if not item:
        return {"success": False, "error": f"Content {content_id} not found"}
    if not item.get("metadata"):
        return {"success": False, "error": f"Content {content_id} has no metadata (generate metadata first)"}

    metadata = json.loads(item["metadata"])
    if not metadata.get("thumbnail_visual_prompt"):
        return {"success": False, "error": f"Content {content_id} metadata missing thumbnail fields (re-generate metadata)"}

    result = generate_thumbnails(
        content_id=content_id,
        metadata=metadata,
        video_path=item["file_path"],
        workspace_path=workspace_path,
    )
    if result.get("success"):
        db.update_content(
            content_id,
            thumbnail_status="generated",
            thumbnail_options=json.dumps(result["variants"]),
        )
    return result


def _do_select_thumbnail(db, content_id: str, variant_index: int = 0) -> dict:
    item = db.get_content(content_id)
    if not item:
        return {"success": False, "error": f"Content {content_id} not found"}
    if not item.get("thumbnail_options"):
        return {"success": False, "error": f"Content {content_id} has no thumbnail variants (generate first)"}

    try:
        variants = json.loads(item["thumbnail_options"])
    except (json.JSONDecodeError, TypeError):
        return {"success": False, "error": "Invalid thumbnail_options data"}

    if variant_index < 0 or variant_index >= len(variants):
        return {"success": False, "error": f"Variant index {variant_index} out of range (0-{len(variants)-1})"}

    selected = variants[variant_index]
    db.update_content(
        content_id,
        thumbnail_path=selected["path"],
        thumbnail_status="selected",
    )
    return {"success": True, "command": "select_thumbnail", "content_id": content_id, "selected": selected}


def _do_auto_schedule(db) -> dict:
    from core.content_manager.scheduler import auto_schedule_all
    result = auto_schedule_all(db)
    return {"success": True, "command": "auto_schedule", **result}


def _do_run_cycle(db, workspace_path: str) -> dict:
    from core.content_manager.run_cycle import run_full_cycle
    result = run_full_cycle(db, workspace_path)
    return {"success": True, "command": "run_cycle", **result}


def _do_research_run(db, workspace_path: str, mode: str, queries: list,
                     account_id: str = None, quota: int = None) -> dict:
    import asyncio
    from core.content_manager.research_agent import ResearchAgent
    from core.content_manager.apify_adapter import ApifyAdapter

    apify = ApifyAdapter()
    agent = ResearchAgent(db, apify=apify)

    if mode == "longform":
        result = asyncio.run(agent.run_longform(queries, account_id=account_id, quota=quota))
    elif mode == "shorts":
        result = asyncio.run(agent.run_shorts(queries, account_id=account_id, quota=quota))
    else:
        return {"success": False, "error": f"Invalid mode: {mode}. Use 'longform' or 'shorts'"}

    return {"success": "error" not in result, "command": "research_run", **result}


def _do_research_briefs(db, run_id: str = None, limit: int = 50) -> dict:
    import asyncio
    from core.content_manager.research_agent import ResearchAgent

    agent = ResearchAgent(db)
    count = asyncio.run(agent.generate_briefs(run_id=run_id, limit=limit))
    return {"success": True, "command": "research_briefs", "briefed": count}


def _do_research_approve(db, candidate_id: str) -> dict:
    ok = db.approve_research_candidate(candidate_id)
    if not ok:
        return {"success": False, "error": f"Cannot approve candidate {candidate_id} (wrong status or not found)"}
    return {"success": True, "command": "research_approve", "candidate_id": candidate_id}


def _do_research_reject(db, candidate_id: str, notes: str = "") -> dict:
    ok = db.reject_research_candidate(candidate_id, notes=notes)
    if not ok:
        return {"success": False, "error": f"Cannot reject candidate {candidate_id} (wrong status or not found)"}
    return {"success": True, "command": "research_reject", "candidate_id": candidate_id}


def _do_research_queue(db, candidate_id: str, queue_status: str = "queued") -> dict:
    ok = db.queue_research_candidate(candidate_id, queue_status)
    if not ok:
        return {"success": False, "error": f"Cannot queue candidate {candidate_id} (must be 'approved' first)"}
    return {"success": True, "command": "research_queue", "candidate_id": candidate_id, "queue_status": queue_status}


def _do_research_build_queue(
    db,
    workspace_path: str,
    session_type: str = "research_longform",
    limit: int = 50,
) -> dict:
    from core.content_manager.research_hotkey_logger import build_candidate_queue

    if session_type not in ("research_longform", "research_shorts"):
        return {
            "success": False,
            "error": f"Invalid session_type: {session_type}. Use 'research_longform' or 'research_shorts'",
        }

    mode = "shorts" if session_type == "research_shorts" else "longform"
    queue = build_candidate_queue(db, mode=mode, limit=limit)

    sessions_dir = Path(workspace_path) / "research" / "sessions"
    sessions_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    queue_path = sessions_dir / f"research_{mode}_queue_{timestamp}.json"

    with open(queue_path, "w", encoding="utf-8") as f:
        json.dump(queue, f, indent=2)

    return {
        "success": True,
        "command": "research_build_queue",
        "session_type": session_type,
        "mode": mode,
        "count": len(queue),
        "queue_file": str(queue_path),
        "queue": queue,
    }


def _do_research_sessions(db, limit: int = 20) -> dict:
    sessions = db.list_research_sessions(limit=limit)
    return {
        "success": True,
        "command": "research_sessions",
        "count": len(sessions),
        "sessions": sessions,
    }


def _do_research_session_start(
    db,
    session_type: str,
    marker_file_path: str = "",
    video_file_path: str = "",
) -> dict:
    if session_type not in ("research_longform", "research_shorts"):
        return {
            "success": False,
            "error": f"Invalid session_type: {session_type}. Use 'research_longform' or 'research_shorts'",
        }

    session_id = db.create_research_session(
        session_type=session_type,
        marker_file_path=marker_file_path,
        video_file_path=video_file_path,
    )
    return {
        "success": True,
        "command": "research_session_start",
        "session_id": session_id,
        "session": db.get_research_session(session_id),
    }


def _do_research_session_stop(
    db,
    session_id: str,
    status: str = "complete",
    error_message: str = "",
) -> dict:
    session = db.get_research_session(session_id)
    if not session:
        return {"success": False, "error": f"Research session {session_id} not found"}

    if status not in ("recording", "complete", "failed", "cancelled"):
        return {
            "success": False,
            "error": "Invalid --session-status. Use recording|complete|failed|cancelled",
        }

    updates = {"status": status}
    if status != "recording":
        updates["completed_at"] = datetime.now(timezone.utc).isoformat()
    if error_message:
        updates["error_message"] = error_message

    db.update_research_session(session_id, **updates)
    return {
        "success": True,
        "command": "research_session_stop",
        "session_id": session_id,
        "session": db.get_research_session(session_id),
    }


# ---------------------------------------------------------------------------
# CLI Commands (cmd_* wrappers — delegate to _do_*, then _emit)
# ---------------------------------------------------------------------------

def cmd_scan(workspace_path: str):
    """Scan edited/ and exported/ for new content."""
    db = _get_db(workspace_path)
    _emit(_do_scan(db, workspace_path))


def cmd_list_content(workspace_path: str, status: str = None,
                     content_type: str = None, source: str = None):
    """List content inventory with optional filters."""
    db = _get_db(workspace_path)
    items = db.get_all_content(
        status=status,
        content_type=content_type,
        source=source,
    )

    _emit({
        "success": True,
        "command": "list_content",
        "count": len(items),
        "items": items,
    })


def cmd_get_content(workspace_path: str, content_id: str):
    """Get a single content item."""
    db = _get_db(workspace_path)
    item = db.get_content(content_id)

    if not item:
        _emit({"success": False, "error": f"Content {content_id} not found"})
        return

    _emit({
        "success": True,
        "command": "get_content",
        "item": item,
    })


def cmd_delete_content(workspace_path: str, content_id: str, delete_file: bool = True):
    """Delete a content item from inventory, optionally removing the file from disk."""
    from pathlib import Path

    db = _get_db(workspace_path)
    item = db.get_content(content_id)
    if not item:
        _emit({"success": False, "error": f"Content {content_id} not found"})
        return

    file_deleted = False
    file_path = item.get("file_path", "")

    # Cancel any related upload jobs
    jobs = db.get_upload_jobs()
    cancelled_jobs = 0
    for j in jobs:
        if j["content_id"] == content_id and j["status"] not in ("done", "failed"):
            db.update_upload_job(j["id"], status="failed", error_message="Content deleted")
            cancelled_jobs += 1

    # Delete file from disk if requested
    if delete_file and file_path:
        p = Path(file_path)
        if p.exists():
            try:
                p.unlink()
                file_deleted = True
            except OSError as e:
                log.warning("Could not delete file %s: %s", file_path, e)

    # Remove from DB
    db.delete_content(content_id)

    _emit({
        "success": True,
        "command": "delete_content",
        "deleted": content_id,
        "file_deleted": file_deleted,
        "cancelled_jobs": cancelled_jobs,
    })


def cmd_list_accounts(workspace_path: str):
    """List all configured accounts."""
    db = _get_db(workspace_path)
    accounts = db.get_all_accounts()

    # Attach schedule rules to each account
    for acc in accounts:
        rules = db.get_schedule_rules(acc["id"])
        acc["schedule_rules"] = rules

    _emit({
        "success": True,
        "command": "list_accounts",
        "count": len(accounts),
        "accounts": accounts,
    })


def cmd_add_account(workspace_path: str, name: str,
                    platform: str = "youtube", channel_url: str = "",
                    daily_cap: int = 4):
    """Add a new platform account."""
    db = _get_db(workspace_path)
    account_id = db.create_account(
        name=name,
        platform=platform,
        channel_url=channel_url,
        daily_upload_cap=daily_cap,
    )

    _emit({
        "success": True,
        "command": "add_account",
        "account_id": account_id,
        "name": name,
    })


def cmd_update_account(workspace_path: str, account_id: str, **kwargs):
    """Update an account's fields (name, channel_url, daily_upload_cap, status)."""
    db = _get_db(workspace_path)
    account = db.get_account(account_id)
    if not account:
        _emit({"success": False, "error": f"Account {account_id} not found"})
        return

    updates = {k: v for k, v in kwargs.items() if v is not None}
    if updates:
        db.update_account(account_id, **updates)

    _emit({
        "success": True,
        "command": "update_account",
        "account_id": account_id,
        "updated": list(updates.keys()),
    })


def cmd_get_schedule_rules(workspace_path: str, account_id: str):
    """Get schedule rules for an account."""
    db = _get_db(workspace_path)
    rules = db.get_schedule_rules(account_id)
    if not rules:
        _emit({"success": False, "error": f"No rules for account {account_id}"})
        return

    _emit({
        "success": True,
        "command": "get_schedule_rules",
        "rules": rules,
    })


def cmd_update_schedule_rules(workspace_path: str, account_id: str, **kwargs):
    """Update schedule rules (max_longs_per_day, max_shorts_per_day, etc)."""
    db = _get_db(workspace_path)
    rules = db.get_schedule_rules(account_id)
    if not rules:
        _emit({"success": False, "error": f"No rules for account {account_id}"})
        return

    updates = {}
    for key in ("max_longs_per_day", "max_shorts_per_day", "jitter_minutes"):
        if key in kwargs and kwargs[key] is not None:
            updates[key] = int(kwargs[key])
    for key in ("preferred_long_times", "preferred_short_times", "topics"):
        if key in kwargs and kwargs[key] is not None:
            import json as _json
            try:
                updates[key] = _json.loads(kwargs[key]) if isinstance(kwargs[key], str) else kwargs[key]
            except Exception:
                updates[key] = kwargs[key]

    if updates:
        db.update_schedule_rules(account_id, **updates)

    _emit({
        "success": True,
        "command": "update_schedule_rules",
        "account_id": account_id,
        "updated": list(updates.keys()),
    })


def cmd_test_telegram(workspace_path: str):
    """Send a test message via Telegram to verify configuration."""
    import asyncio
    try:
        from core.notifications.telegram_bot import TelegramNotifier
        notifier = TelegramNotifier()
        if not notifier.is_configured:
            _emit({"success": False, "error": "Telegram not configured. Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in .env"})
            return

        ok = asyncio.run(notifier.send_message(
            "\U0001f916 <b>LRE Content Manager</b>\n\nTelegram integration is working! "
            "You will receive upload alerts, proactive strategy prompts, and intervention requests here."
        ))
        _emit({"success": ok, "command": "test_telegram"})
    except ImportError:
        _emit({"success": False, "error": "python-telegram-bot not installed. Run: pip install python-telegram-bot"})
    except Exception as e:
        _emit({"success": False, "error": str(e)})


def cmd_reassign(workspace_path: str, content_id: str, account_id: str):
    """Reassign a content item to a different account."""
    db = _get_db(workspace_path)
    _emit(_do_reassign(db, content_id, account_id))


def cmd_generate_metadata_all(workspace_path: str):
    """Generate metadata for all classified/scheduled items that lack it."""
    from core.content_manager.metadata import generate_metadata, rename_content_file
    from core.content_manager.classifier import _extract_frames, _extract_audio_base64
    from pathlib import Path

    db = _get_db(workspace_path)
    # Get all content, then filter to items that need metadata
    all_items = db.get_all_content()
    items = [i for i in all_items if i["status"] in ("classified", "scheduled") and not i.get("metadata")]
    generated = 0
    renamed_count = 0
    errors = []
    for item in items:
        if not item.get("classification"):
            continue
        try:
            classification = json.loads(item["classification"]) if isinstance(item["classification"], str) else item["classification"]
            transcript = item.get("transcript", "") or ""

            # Extract multimodal context
            frames = _extract_frames(item["file_path"], count=5, width=768)
            audio_clips = []
            if item["type"] == "short":
                audio_clips = _extract_audio_base64(item["file_path"])

            metadata = generate_metadata(
                content_type=item["type"],
                duration=item.get("duration_seconds", 0) or 0,
                classification=classification,
                transcript=transcript,
                api_token=os.environ.get("LRE_API__TOKEN", ""),
                frames=frames if frames else None,
                audio_clips=audio_clips if audio_clips else None,
            )
            if metadata:
                db.update_content(item["id"], metadata=json.dumps(metadata))
                generated += 1
                # Rename file to match metadata title
                new_path = rename_content_file(item["file_path"], metadata)
                if new_path:
                    db.update_content(item["id"], file_path=new_path, file_name=Path(new_path).name)
                    renamed_count += 1
        except Exception as e:
            errors.append(f"{item['id']}: {e}")
    _emit({
        "success": True,
        "command": "generate_metadata_all",
        "generated": generated,
        "renamed": renamed_count,
        "total_needing": len(items),
        "errors": errors,
    })


def cmd_delete_account(workspace_path: str, account_id: str):
    """Delete an account."""
    db = _get_db(workspace_path)
    db.delete_account(account_id)

    _emit({
        "success": True,
        "command": "delete_account",
        "account_id": account_id,
    })


def cmd_update_account(workspace_path: str, account_id: str, name: str = None, channel_url: str = None, daily_upload_cap: int = None, description_append: str = None):
    """Update account details."""
    db = _get_db(workspace_path)
    account = db.get_account(account_id)
    if not account:
        _emit({"success": False, "error": f"Account {account_id} not found"})
        return

    # Update fields
    updates = {}
    if name is not None:
        updates["name"] = name
    if channel_url is not None:
        updates["channel_url"] = channel_url
    if daily_upload_cap is not None:
        updates["daily_upload_cap"] = daily_upload_cap
    if description_append is not None:
        updates["description_append"] = description_append

    db.update_account(account_id, **updates)

    _emit({
        "success": True,
        "command": "update_account",
        "account_id": account_id,
        "updates": updates,
    })


def cmd_classify(workspace_path: str, content_id: str):
    """Classify a single content item with AI."""
    db = _get_db(workspace_path)
    _emit(_do_classify(db, content_id))


def cmd_classify_all(workspace_path: str):
    """Classify all unclassified content."""
    db = _get_db(workspace_path)
    _emit(_do_classify_all(db))


def cmd_generate_metadata(workspace_path: str, content_id: str):
    """Generate upload metadata for a classified content item."""
    db = _get_db(workspace_path)
    _emit(_do_generate_metadata(db, content_id))


def cmd_schedule(workspace_path: str, content_id: str,
                account_id: str = None, scheduled_at: str = None):
    """Schedule a single content item."""
    db = _get_db(workspace_path)
    _emit(_do_schedule(db, content_id, account_id, scheduled_at))


def cmd_reschedule(workspace_path: str, content_id: str, scheduled_at: str):
    """Change the scheduled time for a content item."""
    db = _get_db(workspace_path)
    _emit(_do_reschedule(db, content_id, scheduled_at))


def cmd_upload_now(workspace_path: str, content_id: str):
    """Force-create an upload job for a content item immediately, bypassing schedule time."""
    db = _get_db(workspace_path)
    _emit(_do_upload_now(db, content_id))


def cmd_auto_schedule(workspace_path: str):
    """Auto-schedule all unscheduled classified content."""
    db = _get_db(workspace_path)
    _emit(_do_auto_schedule(db))


def cmd_run_cycle(workspace_path: str):
    """Run the full CM cycle: scan → classify → metadata → schedule → jobs."""
    db = _get_db(workspace_path)
    _emit(_do_run_cycle(db, workspace_path))


def _backfill_research_analytics(db) -> int:
    """Backfill performance_views from cm_analytics to cm_research_feedback.

    Finds research candidates that have a linked content_id with analytics data,
    then updates the most recent 'reacted' feedback row with the latest view count.
    Returns the number of candidates backfilled.
    """
    try:
        with db._connect() as conn:
            # Find candidates with content_id that have analytics but no backfill yet
            rows = conn.execute(
                """SELECT rc.id AS candidate_id, a.views
                   FROM cm_research_candidates rc
                   INNER JOIN cm_analytics a ON a.content_id = rc.content_id
                   WHERE rc.content_id IS NOT NULL
                     AND a.views > 0
                   ORDER BY a.scraped_at DESC"""
            ).fetchall()

        backfilled = 0
        seen = set()
        for row in rows:
            cid = row["candidate_id"]
            if cid in seen:
                continue
            seen.add(cid)
            db.backfill_feedback_views(cid, row["views"])
            backfilled += 1

        if backfilled:
            log.info("Backfilled analytics for %d research candidates", backfilled)
        return backfilled
    except Exception as e:
        log.debug("Research analytics backfill failed: %s", e)
        return 0


def cmd_scrape_analytics(workspace_path: str):
    """Run analytics scrape for all connected accounts."""
    import asyncio
    from core.content_manager.analytics import run_analytics_scrape

    db = _get_db(workspace_path)
    result = asyncio.run(run_analytics_scrape(db, workspace_path))

    # Backfill research candidate feedback with fresh analytics
    backfilled = _backfill_research_analytics(db)

    _emit({
        "success": True,
        "command": "scrape_analytics",
        "research_backfilled": backfilled,
        **result,
    })


def cmd_get_channel_analytics(workspace_path: str):
    """Get channel-level analytics for all connected accounts."""
    db = _get_db(workspace_path)
    analytics = db.get_all_channel_analytics()
    accounts = db.get_all_accounts()

    # Enrich with account names and content counts
    account_map = {a["id"]: a for a in accounts}
    enriched = []
    for ca in analytics:
        acc = account_map.get(ca.get("account_id"), {})
        ca["account_name"] = acc.get("name", "Unknown")
        ca["channel_url"] = acc.get("channel_url", "")
        ca["content_scheduled"] = db.count_assigned_content(ca["account_id"])
        enriched.append(ca)

    # For accounts with no analytics yet, include them with zeros
    analytics_account_ids = {ca["account_id"] for ca in analytics}
    for acc in accounts:
        if acc["id"] not in analytics_account_ids:
            enriched.append({
                "account_id": acc["id"],
                "account_name": acc["name"],
                "channel_url": acc.get("channel_url", ""),
                "subscribers": 0,
                "total_views": 0,
                "views_28d": 0,
                "watch_time_hours_28d": 0,
                "subscribers_28d": 0,
                "avg_view_duration_seconds": 0,
                "avg_percentage_viewed_28d": 0,
                "engaged_views_28d": 0,
                "videos_added_28d": 0,
                "impressions_28d": 0,
                "ctr_28d": 0,
                "stayed_to_watch_28d": 0,
                "unique_viewers_28d": 0,
                "avg_views_per_viewer_28d": 0,
                "new_viewers_28d": 0,
                "returning_viewers_28d": 0,
                "casual_viewers_28d": 0,
                "regular_viewers_28d": 0,
                "top_topics": [],
                "audience_demographics": {},
                "scraped_at": None,
                "content_scheduled": db.count_assigned_content(acc["id"]),
            })

    _emit({
        "success": True,
        "command": "get_channel_analytics",
        "count": len(enriched),
        "channel_analytics": enriched,
    })


def cmd_get_insights(workspace_path: str):
    """Generate AI insights from current analytics data."""
    from core.content_manager.insights import generate_insights

    db = _get_db(workspace_path)
    insights = generate_insights(db)

    _emit({
        "success": True,
        "command": "get_insights",
        "count": len(insights),
        "insights": insights,
    })


def cmd_chat(workspace_path: str, message: str):
    """Send a message to the Content Strategist."""
    from core.content_manager.strategist import chat

    db = _get_db(workspace_path)
    result = chat(db, message, workspace_path=workspace_path, source="panel")

    _emit({
        "success": True,
        "command": "chat",
        "response": result["response"],
        "memories_extracted": result.get("memories_extracted", []),
        "notifications": result.get("notifications", []),
        "actions_executed": result.get("actions_executed", []),
    })


def cmd_chat_history(workspace_path: str, limit: int = 50):
    """Get recent chat history."""
    from core.content_manager.strategist import get_chat_history

    db = _get_db(workspace_path)
    messages = get_chat_history(db, limit)

    _emit({
        "success": True,
        "command": "chat_history",
        "count": len(messages),
        "messages": messages,
    })


def cmd_get_memories(workspace_path: str, memory_type: str = None):
    """Get all stored strategist memories."""
    from core.content_manager.strategist import get_memories

    db = _get_db(workspace_path)
    memories = get_memories(db, memory_type)

    _emit({
        "success": True,
        "command": "get_memories",
        "count": len(memories),
        "memories": memories,
    })


def cmd_get_notifications(workspace_path: str, unread_only: bool = True):
    """Get notifications."""
    from core.content_manager.strategist import get_notifications

    db = _get_db(workspace_path)
    notifications = get_notifications(db, unread_only)

    _emit({
        "success": True,
        "command": "get_notifications",
        "count": len(notifications),
        "notifications": notifications,
    })


def cmd_mark_notification_read(workspace_path: str, notification_id: str):
    """Mark a notification as read."""
    from core.content_manager.memory import StrategyMemory

    db = _get_db(workspace_path)
    mem = StrategyMemory(db)
    if notification_id == "all":
        mem.mark_all_read()
    else:
        mem.mark_notification_read(notification_id)

    _emit({"success": True, "command": "mark_read", "id": notification_id})


def cmd_proactive_check(workspace_path: str):
    """Run a proactive strategist check."""
    from core.content_manager.proactive import check_and_notify

    db = _get_db(workspace_path)

    # Optionally connect Telegram
    telegram = None
    try:
        from core.notifications.telegram_bot import TelegramNotifier
        t = TelegramNotifier()
        if t.is_configured:
            telegram = t
    except Exception:
        pass

    notifications = check_and_notify(db, workspace_path, telegram_notifier=telegram)

    _emit({
        "success": True,
        "command": "proactive_check",
    })


def cmd_list_jobs(workspace_path: str):
    """List all upload jobs."""
    db = _get_db(workspace_path)
    jobs = db.get_upload_jobs()
    _emit({
        "success": True,
        "command": "list_jobs",
        "jobs": jobs,
    })


def cmd_stats(workspace_path: str):
    """Get inventory statistics."""
    db = _get_db(workspace_path)

    all_content = db.get_all_content()
    accounts = db.get_all_accounts()
    jobs = db.get_upload_jobs()

    # Count by status
    status_counts = {}
    type_counts = {}
    for item in all_content:
        s = item.get("status", "unknown")
        t = item.get("type", "unknown")
        status_counts[s] = status_counts.get(s, 0) + 1
        type_counts[t] = type_counts.get(t, 0) + 1

    # Count jobs by status
    job_counts = {}
    for job in jobs:
        s = job.get("status", "unknown")
        job_counts[s] = job_counts.get(s, 0) + 1

    _emit({
        "success": True,
        "command": "stats",
        "total_content": len(all_content),
        "total_accounts": len(accounts),
        "total_jobs": len(jobs),
        "content_by_status": status_counts,
        "content_by_type": type_counts,
        "jobs_by_status": job_counts,
    })


def cmd_generate_thumbnail(workspace_path: str, content_id: str):
    """Generate thumbnail variants for a content item."""
    db = _get_db(workspace_path)
    _emit(_do_generate_thumbnail(db, content_id, workspace_path))


def cmd_select_thumbnail(workspace_path: str, content_id: str, variant_index: int = 0):
    """Select a thumbnail variant for a content item."""
    db = _get_db(workspace_path)
    _emit(_do_select_thumbnail(db, content_id, variant_index))


def cmd_rename_all(workspace_path: str):
    """Rename all content files that have metadata to match their titles."""
    from core.content_manager.metadata import rename_content_file
    from pathlib import Path

    db = _get_db(workspace_path)
    all_items = db.get_all_content()
    renamed = 0
    errors = []
    for item in all_items:
        if not item.get("metadata"):
            continue
        try:
            metadata = json.loads(item["metadata"])
            new_path = rename_content_file(item["file_path"], metadata)
            if new_path:
                db.update_content(item["id"], file_path=new_path, file_name=Path(new_path).name)
                renamed += 1
        except Exception as e:
            errors.append(f"{item['id']}: {e}")
    _emit({
        "success": True,
        "command": "rename_all",
        "renamed": renamed,
        "total": len([i for i in all_items if i.get("metadata")]),
        "errors": errors,
    })


# ---------------------------------------------------------------------------
# Research Commands
# ---------------------------------------------------------------------------

def cmd_research_run(workspace_path: str, mode: str, queries: str,
                     account_id: str = None, quota: int = None):
    """Run a research pipeline (longform or shorts)."""
    db = _get_db(workspace_path)
    query_list = [q.strip() for q in queries.split(",") if q.strip()]
    if not query_list:
        _emit({"success": False, "error": "No queries provided. Use --queries 'query1,query2'"})
        return
    _emit(_do_research_run(db, workspace_path, mode, query_list,
                           account_id=account_id, quota=quota))


def cmd_research_briefs(workspace_path: str, run_id: str = None, limit: int = 50):
    """Generate Gemini briefs for unbriefed longform candidates."""
    db = _get_db(workspace_path)
    _emit(_do_research_briefs(db, run_id=run_id, limit=limit))


def cmd_research_list(workspace_path: str, mode: str = None, status: str = None,
                      run_id: str = None, account_id: str = None, limit: int = 50):
    """List research candidates with filters."""
    db = _get_db(workspace_path)
    candidates = db.list_research_candidates(
        run_id=run_id, status=status, target_account_id=account_id,
        mode=mode, limit=limit,
    )
    _emit({
        "success": True,
        "command": "research_list",
        "count": len(candidates),
        "candidates": candidates,
    })


def cmd_research_runs(workspace_path: str, mode: str = None, limit: int = 20):
    """List research runs."""
    db = _get_db(workspace_path)
    runs = db.list_research_runs(mode=mode, limit=limit)
    _emit({
        "success": True,
        "command": "research_runs",
        "count": len(runs),
        "runs": runs,
    })


def cmd_research_approve(workspace_path: str, candidate_id: str):
    """Approve a research candidate."""
    db = _get_db(workspace_path)
    _emit(_do_research_approve(db, candidate_id))


def cmd_research_reject(workspace_path: str, candidate_id: str, notes: str = ""):
    """Reject a research candidate."""
    db = _get_db(workspace_path)
    _emit(_do_research_reject(db, candidate_id, notes=notes))


def cmd_research_queue(workspace_path: str, candidate_id: str, queue_status: str = "queued"):
    """Move an approved candidate to the recording queue."""
    db = _get_db(workspace_path)
    _emit(_do_research_queue(db, candidate_id, queue_status=queue_status))


def cmd_research_build_queue(
    workspace_path: str,
    session_type: str = "research_longform",
    limit: int = 50,
):
    """Build and persist a candidate queue file for a recording session."""
    db = _get_db(workspace_path)
    _emit(_do_research_build_queue(db, workspace_path, session_type=session_type, limit=limit))


def cmd_research_sessions(workspace_path: str, limit: int = 20):
    """List research recording sessions."""
    db = _get_db(workspace_path)
    _emit(_do_research_sessions(db, limit=limit))


def cmd_research_session_start(
    workspace_path: str,
    session_type: str,
    marker_file_path: str = "",
    video_file_path: str = "",
):
    """Create a research recording session record."""
    db = _get_db(workspace_path)
    _emit(_do_research_session_start(
        db,
        session_type=session_type,
        marker_file_path=marker_file_path,
        video_file_path=video_file_path,
    ))


def cmd_research_session_stop(
    workspace_path: str,
    session_id: str,
    status: str = "complete",
    error_message: str = "",
):
    """Stop/finalize a research recording session record."""
    db = _get_db(workspace_path)
    _emit(_do_research_session_stop(db, session_id, status=status, error_message=error_message))


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Content Manager API")
    parser.add_argument(
        "command",
        choices=[
            "scan", "list_content", "get_content", "delete_content",
            "list_accounts", "add_account", "delete_account", "stats",
            "classify", "classify_all", "generate_metadata",
            "schedule", "auto_schedule", "run_cycle",
            "scrape_analytics", "get_channel_analytics", "get_insights",
            "chat", "chat_history", "get_memories", "get_notifications",
            "mark_read", "proactive_check",
            "update_account", "get_schedule_rules", "update_schedule_rules",
            "test_telegram", "reassign", "generate_metadata_all", "rename_all",
            "reschedule", "upload_now", "list_jobs",
            "generate_thumbnail", "select_thumbnail",
            "research_run", "research_briefs", "research_list",
            "research_runs", "research_approve", "research_reject",
            "research_queue", "research_build_queue", "research_sessions",
            "research_session_start", "research_session_stop",
        ],
    )
    parser.add_argument("--workspace-path", required=True, help="Workspace base directory")
    parser.add_argument("--content-id", help="Content ID")
    parser.add_argument("--account-id", help="Account ID")
    parser.add_argument("--name", help="Account name")
    parser.add_argument("--platform", default="youtube", help="Platform (default: youtube)")
    parser.add_argument("--channel-url", default="", help="Channel URL")
    parser.add_argument("--daily-cap", type=int, default=4, help="Daily upload cap")
    parser.add_argument("--scheduled-at", help="ISO datetime for scheduling")
    parser.add_argument("--status", help="Filter by status")
    parser.add_argument("--type", dest="content_type", help="Filter by type (longform/short)")
    parser.add_argument("--source", help="Filter by source (editor/shorts_factory)")
    parser.add_argument("--message", help="Chat message for strategist")
    parser.add_argument("--limit", type=int, default=50, help="Limit for history queries")
    parser.add_argument("--memory-type", help="Filter memories by type")
    parser.add_argument("--notification-id", help="Notification ID")
    parser.add_argument("--unread-only", action="store_true", default=True, help="Only unread notifications")
    parser.add_argument("--max-longs-per-day", type=int, help="Max longform uploads per day")
    parser.add_argument("--max-shorts-per-day", type=int, help="Max shorts uploads per day")
    parser.add_argument("--description-append", help="Custom description footer text")
    parser.add_argument("--jitter-minutes", type=int, help="Schedule jitter in minutes")
    parser.add_argument("--variant-index", type=int, default=0, help="Thumbnail variant index")
    parser.add_argument("--mode", help="Research mode: longform or shorts")
    parser.add_argument("--queries", help="Comma-separated search queries for research")
    parser.add_argument("--run-id", help="Research run ID")
    parser.add_argument("--candidate-id", help="Research candidate ID")
    parser.add_argument("--notes", default="", help="Notes for reject/feedback")
    parser.add_argument("--queue-status", default="queued", help="Queue status: queued or swipe_file_ready")
    parser.add_argument("--quota", type=int, help="Research quota (max candidates)")
    parser.add_argument("--session-id", help="Research session ID")
    parser.add_argument("--session-type", default="research_longform", help="Research session type")
    parser.add_argument("--marker-file-path", default="", help="Marker JSON path for research session")
    parser.add_argument("--video-file-path", default="", help="Video path for research session")
    parser.add_argument("--session-status", default="complete", help="Session status: recording|complete|failed|cancelled")
    parser.add_argument("--error-message", default="", help="Optional error message for session stop")

    args = parser.parse_args()

    if args.command == "scan":
        cmd_scan(args.workspace_path)

    elif args.command == "list_content":
        cmd_list_content(
            args.workspace_path,
            status=args.status,
            content_type=args.content_type,
            source=args.source,
        )

    elif args.command == "get_content":
        if not args.content_id:
            _emit({"success": False, "error": "Missing --content-id"})
            return
        cmd_get_content(args.workspace_path, args.content_id)

    elif args.command == "delete_content":
        if not args.content_id:
            _emit({"success": False, "error": "Missing --content-id"})
            return
        cmd_delete_content(args.workspace_path, args.content_id)

    elif args.command == "list_accounts":
        cmd_list_accounts(args.workspace_path)

    elif args.command == "add_account":
        if not args.name:
            _emit({"success": False, "error": "Missing --name"})
            return
        cmd_add_account(
            args.workspace_path,
            name=args.name,
            platform=args.platform,
            channel_url=args.channel_url,
            daily_cap=args.daily_cap,
        )

    elif args.command == "delete_account":
        if not args.account_id:
            _emit({"success": False, "error": "Missing --account-id"})
            return
        cmd_delete_account(args.workspace_path, args.account_id)

    elif args.command == "classify":
        if not args.content_id:
            _emit({"success": False, "error": "Missing --content-id"})
            return
        cmd_classify(args.workspace_path, args.content_id)

    elif args.command == "classify_all":
        cmd_classify_all(args.workspace_path)

    elif args.command == "generate_metadata":
        if not args.content_id:
            _emit({"success": False, "error": "Missing --content-id"})
            return
        cmd_generate_metadata(args.workspace_path, args.content_id)

    elif args.command == "schedule":
        if not args.content_id:
            _emit({"success": False, "error": "Missing --content-id"})
            return
        cmd_schedule(
            args.workspace_path, args.content_id,
            account_id=args.account_id,
            scheduled_at=args.scheduled_at,
        )

    elif args.command == "auto_schedule":
        cmd_auto_schedule(args.workspace_path)

    elif args.command == "run_cycle":
        cmd_run_cycle(args.workspace_path)

    elif args.command == "scrape_analytics":
        cmd_scrape_analytics(args.workspace_path)

    elif args.command == "get_channel_analytics":
        cmd_get_channel_analytics(args.workspace_path)

    elif args.command == "get_insights":
        cmd_get_insights(args.workspace_path)

    elif args.command == "chat":
        if not args.message:
            _emit({"success": False, "error": "Missing --message"})
            return
        cmd_chat(args.workspace_path, args.message)

    elif args.command == "chat_history":
        cmd_chat_history(args.workspace_path, limit=args.limit)

    elif args.command == "get_memories":
        cmd_get_memories(args.workspace_path, memory_type=args.memory_type)

    elif args.command == "get_notifications":
        cmd_get_notifications(args.workspace_path, unread_only=args.unread_only)

    elif args.command == "mark_read":
        if not args.notification_id:
            _emit({"success": False, "error": "Missing --notification-id"})
            return
        cmd_mark_notification_read(args.workspace_path, args.notification_id)

    elif args.command == "proactive_check":
        cmd_proactive_check(args.workspace_path)

    elif args.command == "update_account":
        if not args.account_id:
            _emit({"success": False, "error": "Missing --account-id"})
            return
        cmd_update_account(
            args.workspace_path, args.account_id,
            name=args.name,
            channel_url=args.channel_url,
            daily_upload_cap=args.daily_cap if hasattr(args, 'daily_cap') else None,
            description_append=getattr(args, 'description_append', None),
        )

    elif args.command == "get_schedule_rules":
        if not args.account_id:
            _emit({"success": False, "error": "Missing --account-id"})
            return
        cmd_get_schedule_rules(args.workspace_path, args.account_id)

    elif args.command == "update_schedule_rules":
        if not args.account_id:
            _emit({"success": False, "error": "Missing --account-id"})
            return
        cmd_update_schedule_rules(
            args.workspace_path, args.account_id,
            max_longs_per_day=args.max_longs_per_day,
            max_shorts_per_day=args.max_shorts_per_day,
            jitter_minutes=args.jitter_minutes,
        )

    elif args.command == "test_telegram":
        cmd_test_telegram(args.workspace_path)

    elif args.command == "reassign":
        if not args.content_id or not args.account_id:
            _emit({"success": False, "error": "Missing --content-id or --account-id"})
            return
        cmd_reassign(args.workspace_path, args.content_id, args.account_id)

    elif args.command == "generate_metadata_all":
        cmd_generate_metadata_all(args.workspace_path)

    elif args.command == "rename_all":
        cmd_rename_all(args.workspace_path)

    elif args.command == "reschedule":
        if not args.content_id or not args.scheduled_at:
            _emit({"success": False, "error": "Missing --content-id or --scheduled-at"})
            return
        cmd_reschedule(args.workspace_path, args.content_id, args.scheduled_at)

    elif args.command == "upload_now":
        if not args.content_id:
            _emit({"success": False, "error": "Missing --content-id"})
            return
        cmd_upload_now(args.workspace_path, args.content_id)

    elif args.command == "generate_thumbnail":
        if not args.content_id:
            _emit({"success": False, "error": "Missing --content-id"})
            return
        cmd_generate_thumbnail(args.workspace_path, args.content_id)

    elif args.command == "select_thumbnail":
        if not args.content_id:
            _emit({"success": False, "error": "Missing --content-id"})
            return
        cmd_select_thumbnail(args.workspace_path, args.content_id, args.variant_index)

    elif args.command == "list_jobs":
        cmd_list_jobs(args.workspace_path)

    elif args.command == "stats":
        cmd_stats(args.workspace_path)

    elif args.command == "research_run":
        if not args.mode or not args.queries:
            _emit({"success": False, "error": "Missing --mode and/or --queries"})
            return
        cmd_research_run(
            args.workspace_path, args.mode, args.queries,
            account_id=args.account_id, quota=args.quota,
        )

    elif args.command == "research_briefs":
        cmd_research_briefs(
            args.workspace_path,
            run_id=getattr(args, 'run_id', None),
            limit=args.limit,
        )

    elif args.command == "research_list":
        cmd_research_list(
            args.workspace_path,
            mode=args.mode, status=args.status,
            run_id=getattr(args, 'run_id', None),
            account_id=args.account_id, limit=args.limit,
        )

    elif args.command == "research_runs":
        cmd_research_runs(args.workspace_path, mode=args.mode, limit=args.limit)

    elif args.command == "research_approve":
        cid = getattr(args, 'candidate_id', None)
        if not cid:
            _emit({"success": False, "error": "Missing --candidate-id"})
            return
        cmd_research_approve(args.workspace_path, cid)

    elif args.command == "research_reject":
        cid = getattr(args, 'candidate_id', None)
        if not cid:
            _emit({"success": False, "error": "Missing --candidate-id"})
            return
        cmd_research_reject(args.workspace_path, cid, notes=args.notes)

    elif args.command == "research_queue":
        cid = getattr(args, 'candidate_id', None)
        if not cid:
            _emit({"success": False, "error": "Missing --candidate-id"})
            return
        cmd_research_queue(args.workspace_path, cid, queue_status=args.queue_status)

    elif args.command == "research_build_queue":
        cmd_research_build_queue(
            args.workspace_path,
            session_type=getattr(args, 'session_type', 'research_longform'),
            limit=args.limit,
        )

    elif args.command == "research_sessions":
        cmd_research_sessions(args.workspace_path, limit=args.limit)

    elif args.command == "research_session_start":
        cmd_research_session_start(
            args.workspace_path,
            session_type=getattr(args, 'session_type', 'research_longform'),
            marker_file_path=getattr(args, 'marker_file_path', ''),
            video_file_path=getattr(args, 'video_file_path', ''),
        )

    elif args.command == "research_session_stop":
        sid = getattr(args, 'session_id', None)
        if not sid:
            _emit({"success": False, "error": "Missing --session-id"})
            return
        cmd_research_session_stop(
            args.workspace_path,
            sid,
            status=getattr(args, 'session_status', 'complete'),
            error_message=getattr(args, 'error_message', ''),
        )


if __name__ == "__main__":
    main()
