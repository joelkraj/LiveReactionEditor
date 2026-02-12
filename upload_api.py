"""
Upload Worker API — CLI entry point for the Playwright-based uploader.

Spawned by Tauri as a long-lived process (same pattern as sf_batch_api.py).
Emits JSON lines to stdout for Tauri to capture.

Commands:
  run_worker        — Start the upload worker loop (long-lived)
  connect_account   — Open browser for manual login
  resume_job        — Resume a paused job after human intervention
  cancel_job        — Cancel a job
  status            — Worker status + active job
  list_jobs         — List all upload jobs
"""

import argparse
import asyncio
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
    """Print a JSON event line to stdout."""
    print(json.dumps(data, default=str), flush=True)


def _get_db(workspace_path: str):
    from core.content_manager.db import CMDatabase
    db_path = str(Path(workspace_path) / "lre.db")
    return CMDatabase(db_path)


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

def cmd_run_worker(workspace_path: str):
    """Start the upload worker loop."""
    from core.uploader.worker import UploadWorker

    db = _get_db(workspace_path)

    def on_event(event):
        _emit(event)

    worker = UploadWorker(db, workspace_path, on_event=on_event)

    _emit({"type": "worker_status", "running": True})

    try:
        asyncio.run(worker.run(poll_interval=10.0))
    except KeyboardInterrupt:
        worker.stop()
    finally:
        _emit({"type": "worker_status", "running": False})


def cmd_connect_account(workspace_path: str, account_id: str):
    """Open a browser for manual login to an account."""
    from core.uploader.profiles import launch_browser_for_login

    db = _get_db(workspace_path)
    account = db.get_account(account_id)
    if not account:
        _emit({"success": False, "error": f"Account {account_id} not found"})
        return

    _emit({"type": "connect_started", "account_id": account_id, "name": account["name"]})

    try:
        asyncio.run(launch_browser_for_login(workspace_path, account_id))
        db.update_account(account_id, status="connected")
        _emit({"success": True, "command": "connect_account", "account_id": account_id})
    except Exception as e:
        _emit({"success": False, "error": str(e)})


def cmd_resume_job(workspace_path: str, job_id: str):
    """Resume a paused job (re-queue it)."""
    db = _get_db(workspace_path)
    job = db.get_upload_job(job_id)
    if not job:
        _emit({"success": False, "error": f"Job {job_id} not found"})
        return

    if job["status"] not in ("needs_login", "needs_captcha", "needs_2fa", "ui_changed", "failed"):
        _emit({"success": False, "error": f"Job {job_id} status is '{job['status']}', cannot resume"})
        return

    db.update_upload_job(job_id, status="queued", error_message="")
    _emit({"success": True, "command": "resume_job", "job_id": job_id})


def cmd_cancel_job(workspace_path: str, job_id: str):
    """Cancel an upload job."""
    db = _get_db(workspace_path)
    job = db.get_upload_job(job_id)
    if not job:
        _emit({"success": False, "error": f"Job {job_id} not found"})
        return

    from datetime import datetime, timezone
    db.update_upload_job(
        job_id, status="failed",
        error_message="Cancelled by user",
        completed_at=datetime.now(timezone.utc).isoformat(),
    )

    # Reset content status back to scheduled
    db.update_content(job["content_id"], status="scheduled", error_message="Upload cancelled")

    _emit({"success": True, "command": "cancel_job", "job_id": job_id})


def cmd_list_jobs(workspace_path: str):
    """List all upload jobs."""
    db = _get_db(workspace_path)
    jobs = db.get_upload_jobs()
    _emit({"success": True, "command": "list_jobs", "count": len(jobs), "jobs": jobs})


def cmd_status(workspace_path: str):
    """Get worker status summary."""
    db = _get_db(workspace_path)
    jobs = db.get_upload_jobs()

    status_counts = {}
    for job in jobs:
        s = job.get("status", "unknown")
        status_counts[s] = status_counts.get(s, 0) + 1

    needs_action = db.get_needs_action_jobs()

    _emit({
        "success": True,
        "command": "status",
        "total_jobs": len(jobs),
        "jobs_by_status": status_counts,
        "needs_action": len(needs_action),
        "needs_action_jobs": needs_action,
    })


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Upload Worker API")
    parser.add_argument(
        "command",
        choices=["run_worker", "connect_account", "resume_job", "cancel_job",
                 "list_jobs", "status"],
    )
    parser.add_argument("--workspace-path", required=True, help="Workspace base directory")
    parser.add_argument("--account-id", help="Account ID")
    parser.add_argument("--job-id", help="Upload job ID")

    args = parser.parse_args()

    if args.command == "run_worker":
        cmd_run_worker(args.workspace_path)

    elif args.command == "connect_account":
        if not args.account_id:
            _emit({"success": False, "error": "Missing --account-id"})
            return
        cmd_connect_account(args.workspace_path, args.account_id)

    elif args.command == "resume_job":
        if not args.job_id:
            _emit({"success": False, "error": "Missing --job-id"})
            return
        cmd_resume_job(args.workspace_path, args.job_id)

    elif args.command == "cancel_job":
        if not args.job_id:
            _emit({"success": False, "error": "Missing --job-id"})
            return
        cmd_cancel_job(args.workspace_path, args.job_id)

    elif args.command == "list_jobs":
        cmd_list_jobs(args.workspace_path)

    elif args.command == "status":
        cmd_status(args.workspace_path)


if __name__ == "__main__":
    main()
