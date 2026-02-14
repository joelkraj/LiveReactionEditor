"""
Batch automation API — long-lived process entry point.

Spawned by Tauri as a background process (like main_live.py).
Watches the longform/inbox/ folder and processes videos through
the existing editor engine pipeline.

Emits JSON lines to stdout for Tauri to capture:
  {"type": "batch_status", "running": true, "paused": false}
  {"type": "job_update", "job_id": "abc123", "status": "processing", ...}
  {"type": "jobs_list", "jobs": [...]}
"""

import argparse
import asyncio
import json
import logging
import os
import shutil
import signal
import sys
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
log = logging.getLogger(__name__)


def _emit(data: dict):
    """Print a JSON event line to stdout."""
    print(json.dumps(data), flush=True)


def main():
    parser = argparse.ArgumentParser(description="Batch automation for long-form videos")
    parser.add_argument("command", choices=["start", "status", "pause", "resume", "stop", "list_jobs", "delete_job"])
    parser.add_argument("--workspace-path", required=False, help="Workspace base directory")
    parser.add_argument("--job-id", required=False, help="Job ID for delete_job command")
    args = parser.parse_args()

    if args.command == "start":
        if not args.workspace_path:
            _emit({"success": False, "error": "No --workspace-path provided"})
            return
        _run_batch_loop(args.workspace_path)

    elif args.command == "list_jobs":
        if not args.workspace_path:
            _emit({"success": False, "error": "No --workspace-path provided"})
            return
        _list_jobs(args.workspace_path)

    elif args.command == "delete_job":
        if not args.workspace_path or not args.job_id:
            _emit({"success": False, "error": "Missing --workspace-path or --job-id"})
            return
        _delete_job(args.workspace_path, args.job_id)

    elif args.command == "status":
        # Status is only meaningful for the running process; for a short call, just return jobs
        if not args.workspace_path:
            _emit({"success": False, "error": "No --workspace-path provided"})
            return
        _list_jobs(args.workspace_path)

    else:
        _emit({"success": False, "error": f"Command '{args.command}' must be sent as signal to running process"})


def _get_db(workspace_path: str):
    from core.video.batch.database import BatchDatabase
    db_path = str(Path(workspace_path) / "lre.db")
    return BatchDatabase(db_path)


def _get_workspace_paths(workspace_path: str) -> dict:
    from core.workspace import get_workspace_paths
    return get_workspace_paths(workspace_path)


def _list_jobs(workspace_path: str):
    db = _get_db(workspace_path)
    jobs = db.get_all_jobs()
    _emit({"success": True, "jobs": jobs})


def _delete_job(workspace_path: str, job_id: str):
    db = _get_db(workspace_path)
    db.delete_job(job_id)
    _emit({"success": True, "deleted": job_id})


def _run_batch_loop(workspace_path: str):
    """Start the long-lived batch processing loop with folder watching."""
    from core.video.batch.database import BatchDatabase
    from core.video.batch.watcher import InboxWatcher
    from core.video.batch.runner import BatchRunner
    from core.workspace import get_workspace_paths, ensure_workspace

    # Ensure workspace exists
    paths = ensure_workspace(workspace_path)
    db_path = str(Path(workspace_path) / "lre.db")
    db = BatchDatabase(db_path)

    inbox_path = paths.get("longform/inbox", "")
    processing_path = paths.get("longform/processing", "")

    if not inbox_path or not processing_path:
        _emit({"success": False, "error": "Workspace paths not resolved"})
        return

    runner = BatchRunner(db, paths, workspace_path)

    def on_new_file(file_path: str):
        """Called when a new video file appears in inbox."""
        filename = Path(file_path).name
        dest = Path(processing_path) / filename

        # Move to processing directory
        try:
            shutil.move(file_path, str(dest))
            log.info("Moved %s to processing/", filename)
        except Exception as e:
            log.error("Failed to move file: %s", e)
            return

        # Create job entry
        job_id = db.create_job(str(dest))
        _emit({"type": "job_created", "job_id": job_id, "file": filename})

    # Start watcher for manual inbox
    watcher = InboxWatcher(inbox_path, on_new_file)
    watcher.start()

    # Also watch research_inbox/ for auto-slicer output
    research_inbox = paths.get("longform/research_inbox", "")
    research_watcher = None
    if research_inbox:
        Path(research_inbox).mkdir(parents=True, exist_ok=True)
        research_watcher = InboxWatcher(research_inbox, on_new_file)
        research_watcher.start()
        log.info("Also watching research inbox: %s", research_inbox)

    # Scan for existing files in inbox
    watcher.scan_existing()
    if research_watcher:
        research_watcher.scan_existing()

    _emit({"type": "batch_status", "running": True, "paused": False, "inbox": inbox_path,
           "research_inbox": research_inbox})

    # Handle graceful shutdown
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    def shutdown_handler(sig, frame):
        log.info("Received shutdown signal")
        runner.stop()
        watcher.stop()
        if research_watcher:
            research_watcher.stop()

    signal.signal(signal.SIGTERM, shutdown_handler)
    signal.signal(signal.SIGINT, shutdown_handler)

    try:
        loop.run_until_complete(runner.run_loop())
    except KeyboardInterrupt:
        log.info("Batch loop interrupted")
    finally:
        watcher.stop()
        loop.close()
        _emit({"type": "batch_status", "running": False, "paused": False})


if __name__ == "__main__":
    main()
