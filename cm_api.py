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


def cmd_delete_account(workspace_path: str, account_id: str):
    """Delete an account."""
    db = _get_db(workspace_path)
    db.delete_account(account_id)

    _emit({
        "success": True,
        "command": "delete_account",
        "deleted": account_id,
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
        ],
    )
    parser.add_argument("--workspace-path", required=True, help="Workspace base directory")
    parser.add_argument("--content-id", help="Content ID")
    parser.add_argument("--account-id", help="Account ID")
    parser.add_argument("--name", help="Account name")
    parser.add_argument("--platform", default="youtube", help="Platform (default: youtube)")
    parser.add_argument("--channel-url", default="", help="Channel URL")
    parser.add_argument("--daily-cap", type=int, default=4, help="Daily upload cap")
    parser.add_argument("--status", help="Filter by status")
    parser.add_argument("--type", dest="content_type", help="Filter by type (longform/short)")
    parser.add_argument("--source", help="Filter by source (editor/shorts_factory)")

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

    elif args.command == "stats":
        cmd_stats(args.workspace_path)


if __name__ == "__main__":
    main()
