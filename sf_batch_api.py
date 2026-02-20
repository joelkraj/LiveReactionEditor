"""
Shorts Factory batch automation API — long-lived process entry point.

Spawned by Tauri as a background process (like batch_api.py for long-form).
Watches the shorts_factory/inbox/ folder for new recordings + markers,
then automatically analyzes and exports all detected clips.

Emits JSON lines to stdout for Tauri to capture:
  {"type": "sf_batch_status", "running": true, "paused": false}
  {"type": "sf_job_update", "job_id": "abc123", "status": "processing", ...}
  {"type": "sf_batch_jobs", "jobs": [...]}
"""

import argparse
import asyncio
import json
import logging
import os
import signal
import sys
from datetime import datetime
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
log = logging.getLogger(__name__)


def _emit(data: dict):
    """Print a JSON event line to stdout."""
    print(json.dumps(data), flush=True)


def main():
    parser = argparse.ArgumentParser(description="Shorts Factory batch automation")
    parser.add_argument("command", choices=["start", "status", "list_jobs", "delete_job"])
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
        if not args.workspace_path:
            _emit({"success": False, "error": "No --workspace-path provided"})
            return
        _list_jobs(args.workspace_path)

    else:
        _emit({"success": False, "error": f"Unknown command '{args.command}'"})


def _get_db(workspace_path: str):
    from core.shorts_factory.session_db import SFDatabase
    db_path = str(Path(workspace_path) / "lre.db")
    return SFDatabase(db_path)


def _list_jobs(workspace_path: str):
    db = _get_db(workspace_path)
    jobs = db.get_all_batch_jobs()
    _emit({"success": True, "jobs": jobs})


def _delete_job(workspace_path: str, job_id: str):
    db = _get_db(workspace_path)
    db.delete_batch_job(job_id)
    _emit({"success": True, "deleted": job_id})


def _run_batch_loop(workspace_path: str):
    """Start the long-lived SF batch processing loop with folder watching."""
    from core.shorts_factory.session_db import SFDatabase
    from core.shorts_factory.watcher import SFInboxWatcher
    from core.shorts_factory.runner import SFBatchRunner
    from core.workspace import ensure_workspace

    # DEBUG LOGGING
    debug_log_path = os.path.join(os.getcwd(), "sf_debug.log")
    with open(debug_log_path, "a") as f:
        f.write(f"\n--- Starting SF Batch API at {datetime.now()} ---\n")
        f.write(f"Workspace path argument: '{workspace_path}'\n")

    # Ensure workspace exists
    paths = ensure_workspace(workspace_path)
    db_path = str(Path(workspace_path) / "lre.db")
    db = SFDatabase(db_path)

    inbox_path = paths.get("shorts_factory/inbox", "")
    
    with open(debug_log_path, "a") as f:
        f.write(f"Resolved inbox path: '{inbox_path}'\n")
        f.write(f"Inbox exists? {os.path.exists(inbox_path)}\n")
        if os.path.exists(inbox_path):
            f.write(f"Inbox content: {os.listdir(inbox_path)}\n")

    if not inbox_path:
        _emit({"success": False, "error": "Workspace shorts_factory/inbox path not resolved"})
        return

    runner = SFBatchRunner(db, workspace_path)

    def on_new_file(video_path: str, marker_path):
        """Called when a new video file appears in inbox."""
        filename = Path(video_path).name
        
        with open(debug_log_path, "a") as f:
            f.write(f"on_new_file triggered for: {filename}\n")
            f.write(f"Marker path: {marker_path}\n")

        # Check if already processed
        if db.is_file_processed(video_path):
            log.info("Skipping already-processed file: %s", filename)
            return

        if not marker_path:
            log.warning("No marker file found for %s — skipping", filename)
            _emit({"type": "sf_batch_warning", "file": filename,
                   "message": "No marker file found (no exact name match or unambiguous time-proximity match)"})
            return

        # Create job entry
        job_id = db.create_batch_job(video_path, marker_path)
        db.mark_file_processed(video_path)
        _emit({"type": "sf_job_created", "job_id": job_id, "file": filename,
               "marker": Path(marker_path).name})
        log.info("Created SF batch job %s: %s + %s",
                 job_id, filename, Path(marker_path).name)

    # Start watcher for manual inbox
    watcher = SFInboxWatcher(inbox_path, on_new_file)
    watcher.start()

    # Also watch research_inbox/ for auto-slicer output
    research_inbox = str(Path(workspace_path) / "shorts_factory" / "research_inbox")
    research_watcher = None
    if research_inbox:
        Path(research_inbox).mkdir(parents=True, exist_ok=True)
        research_watcher = SFInboxWatcher(research_inbox, on_new_file)
        research_watcher.start()
        log.info("Also watching SF research inbox: %s", research_inbox)

    # Scan for existing files in inbox
    with open(debug_log_path, "a") as f:
        f.write("Scanning existing files...\n")
        
    watcher.scan_existing()
    if research_watcher:
        research_watcher.scan_existing()

    _emit({"type": "sf_batch_status", "running": True, "paused": False, "inbox": inbox_path,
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
        log.info("SF batch loop interrupted")
    finally:
        watcher.stop()
        loop.close()
        _emit({"type": "sf_batch_status", "running": False, "paused": False})


if __name__ == "__main__":
    main()
