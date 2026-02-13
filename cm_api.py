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
# Commands
# ---------------------------------------------------------------------------

def cmd_scan(workspace_path: str):
    """Scan edited/ and exported/ for new content."""
    from core.content_manager.scanner import scan_directories

    db = _get_db(workspace_path)
    new_count = scan_directories(db, workspace_path)

    _emit({
        "success": True,
        "command": "scan",
        "new_items": new_count,
        "total_items": len(db.get_all_content()),
    })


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


def cmd_delete_content(workspace_path: str, content_id: str):
    """Delete a content item from inventory."""
    db = _get_db(workspace_path)
    db.delete_content(content_id)

    _emit({
        "success": True,
        "command": "delete_content",
        "deleted": content_id,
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


def cmd_delete_account(workspace_path: str, account_id: str):
    """Delete an account."""
    db = _get_db(workspace_path)
    db.delete_account(account_id)

    _emit({
        "success": True,
        "command": "delete_account",
        "deleted": account_id,
    })


def cmd_classify(workspace_path: str, content_id: str):
    """Classify a single content item with AI."""
    from core.content_manager.classifier import classify_content

    db = _get_db(workspace_path)
    item = db.get_content(content_id)
    if not item:
        _emit({"success": False, "error": f"Content {content_id} not found"})
        return

    if item["status"] not in ("scanned", "classified"):
        _emit({"success": False, "error": f"Content {content_id} status is '{item['status']}', expected 'scanned'"})
        return

    result = classify_content(
        video_path=item["file_path"],
        content_type=item["type"],
        duration=item.get("duration_seconds", 0) or 0,
    )

    if not result:
        db.update_content(content_id, error_message="Classification failed")
        _emit({"success": False, "error": "Classification failed (check logs)"})
        return

    # Store transcript + classification
    transcript = result.pop("transcript", "")
    db.update_content(
        content_id,
        status="classified",
        transcript=transcript,
        classification=json.dumps(result),
    )

    _emit({
        "success": True,
        "command": "classify",
        "content_id": content_id,
        "classification": result,
    })


def cmd_classify_all(workspace_path: str):
    """Classify all unclassified content."""
    from core.content_manager.classifier import classify_content

    db = _get_db(workspace_path)
    items = db.get_unclassified_content()

    if not items:
        _emit({"success": True, "command": "classify_all", "classified": 0, "total": 0})
        return

    classified = 0
    failed = 0

    for item in items:
        log.info("Classifying %s (%s)...", item["file_name"], item["id"])

        result = classify_content(
            video_path=item["file_path"],
            content_type=item["type"],
            duration=item.get("duration_seconds", 0) or 0,
        )

        if result:
            transcript = result.pop("transcript", "")
            db.update_content(
                item["id"],
                status="classified",
                transcript=transcript,
                classification=json.dumps(result),
            )
            classified += 1
            # Emit progress
            _emit({
                "type": "cm_classify_progress",
                "content_id": item["id"],
                "file_name": item["file_name"],
                "classification": result,
                "progress": classified,
                "total": len(items),
            })
        else:
            db.update_content(item["id"], error_message="Classification failed")
            failed += 1

    _emit({
        "success": True,
        "command": "classify_all",
        "classified": classified,
        "failed": failed,
        "total": len(items),
    })


def cmd_generate_metadata(workspace_path: str, content_id: str):
    """Generate upload metadata for a classified content item."""
    from core.content_manager.metadata import generate_metadata

    db = _get_db(workspace_path)
    item = db.get_content(content_id)
    if not item:
        _emit({"success": False, "error": f"Content {content_id} not found"})
        return

    if not item.get("classification"):
        _emit({"success": False, "error": f"Content {content_id} not classified yet"})
        return

    classification = json.loads(item["classification"])
    transcript = item.get("transcript", "")

    metadata = generate_metadata(
        content_type=item["type"],
        duration=item.get("duration_seconds", 0) or 0,
        classification=classification,
        transcript=transcript,
    )

    if not metadata:
        _emit({"success": False, "error": "Metadata generation failed (check logs)"})
        return

    db.update_content(content_id, metadata=json.dumps(metadata))

    _emit({
        "success": True,
        "command": "generate_metadata",
        "content_id": content_id,
        "metadata": metadata,
    })


def cmd_schedule(workspace_path: str, content_id: str,
                account_id: str = None, scheduled_at: str = None):
    """Schedule a single content item."""
    from core.content_manager.scheduler import schedule_content

    db = _get_db(workspace_path)
    result = schedule_content(db, content_id, account_id, scheduled_at)

    if not result:
        _emit({"success": False, "error": f"Failed to schedule content {content_id}"})
        return

    _emit({
        "success": True,
        "command": "schedule",
        "content_id": content_id,
        "account_id": result.get("account_id"),
        "scheduled_at": result.get("scheduled_at"),
    })


def cmd_auto_schedule(workspace_path: str):
    """Auto-schedule all unscheduled classified content."""
    from core.content_manager.scheduler import auto_schedule_all

    db = _get_db(workspace_path)
    result = auto_schedule_all(db)

    _emit({
        "success": True,
        "command": "auto_schedule",
        **result,
    })


def cmd_run_cycle(workspace_path: str):
    """Run the full CM cycle: scan → classify → metadata → schedule → jobs."""
    from core.content_manager.run_cycle import run_full_cycle

    db = _get_db(workspace_path)
    result = run_full_cycle(db, workspace_path)

    _emit({
        "success": True,
        "command": "run_cycle",
        **result,
    })


def cmd_scrape_analytics(workspace_path: str):
    """Run analytics scrape for all connected accounts."""
    import asyncio
    from core.content_manager.analytics import run_analytics_scrape

    db = _get_db(workspace_path)
    result = asyncio.run(run_analytics_scrape(db, workspace_path))

    _emit({
        "success": True,
        "command": "scrape_analytics",
        **result,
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
    result = chat(db, message)

    _emit({
        "success": True,
        "command": "chat",
        "response": result["response"],
        "memories_extracted": result.get("memories_extracted", []),
        "notifications": result.get("notifications", []),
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
        "count": len(notifications),
        "notifications": notifications,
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
            "scrape_analytics", "get_insights",
            "chat", "chat_history", "get_memories", "get_notifications",
            "mark_read", "proactive_check",
            "update_account", "get_schedule_rules", "update_schedule_rules",
            "test_telegram",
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
    parser.add_argument("--jitter-minutes", type=int, help="Schedule jitter in minutes")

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

    elif args.command == "stats":
        cmd_stats(args.workspace_path)


if __name__ == "__main__":
    main()
