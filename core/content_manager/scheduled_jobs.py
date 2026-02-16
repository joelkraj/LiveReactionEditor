"""
Scheduled Jobs Service — runs nightly research and other scheduled tasks.

Runs as a background service, checking every minute if it's time to run
scheduled jobs (like nightly research at 5 AM).

Usage:
    python -m core.content_manager.scheduled_jobs <workspace_path>
"""

import asyncio
import logging
import os
import signal
import sys
from datetime import datetime, timezone

# Load .env before anything reads environment variables
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from .nightly_research import (
    should_run_nightly_research,
    is_nightly_research_time,
    run_nightly_research,
)
from .db import CMDatabase

log = logging.getLogger(__name__)


class ScheduledJobsService:
    """Background service that runs scheduled jobs."""

    def __init__(self, workspace_path: str):
        self.workspace_path = workspace_path
        self._running = False
        self._last_check_minute = None

    async def start(self):
        """Start the scheduled jobs service."""
        log.info("Starting Scheduled Jobs Service for workspace: %s", self.workspace_path)
        self._running = True

        # Handle shutdown signals
        loop = asyncio.get_running_loop()

        def shutdown():
            log.info("Shutdown signal received")
            self._running = False

        if sys.platform != "win32":
            loop.add_signal_handler(signal.SIGINT, shutdown)
            loop.add_signal_handler(signal.SIGTERM, shutdown)

        # Main loop
        while self._running:
            await self._tick()
            await asyncio.sleep(60)  # Check every minute

        log.info("Scheduled Jobs Service stopped")

    def stop(self):
        """Stop the service."""
        log.info("Stopping Scheduled Jobs Service")
        self._running = False

    async def _tick(self):
        """Check if any scheduled jobs need to run."""
        now = datetime.now(timezone.utc)
        current_minute = now.hour * 60 + now.minute

        # Only check once per minute to avoid duplicate runs
        if self._last_check_minute == current_minute:
            return
        self._last_check_minute = current_minute

        # Check nightly research
        if should_run_nightly_research() and is_nightly_research_time():
            log.info("Time for nightly research (hour: %d), running...", os.getenv("CM_NIGHTLY_RESEARCH_HOUR", "5"))
            try:
                db = CMDatabase(self.workspace_path)
                await run_nightly_research(db, self.workspace_path)
            except Exception as e:
                log.error("Nightly research failed: %s", e)


async def main(workspace_path: str):
    """Entry point for scheduled jobs service."""
    service = ScheduledJobsService(workspace_path)

    try:
        await service.start()
    except KeyboardInterrupt:
        log.info("Interrupted by user")
        service.stop()
    except Exception as e:
        log.error("Scheduled jobs service crashed: %s", e)
        raise


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python -m core.content_manager.scheduled_jobs <workspace_path>")
        sys.exit(1)

    workspace_path = sys.argv[1]
    asyncio.run(main(workspace_path))
