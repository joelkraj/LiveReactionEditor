"""
Folder watcher for batch automation.

Watches the longform/inbox/ directory for new video files,
waits for them to finish writing, then queues them for processing.
"""

import os
import time
import shutil
import logging
import threading
from pathlib import Path
from typing import Callable, Optional, Set

from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler, FileCreatedEvent

log = logging.getLogger(__name__)

VIDEO_EXTENSIONS = {".mp4", ".mkv", ".mov", ".avi", ".webm"}
FILE_STABLE_SECONDS = 2  # Wait for file size to stabilize


class _InboxHandler(FileSystemEventHandler):
    """Watchdog handler that detects new video files in the inbox."""

    def __init__(self, on_new_file: Callable[[str], None]):
        super().__init__()
        self._on_new_file = on_new_file
        self._pending: Set[str] = set()

    def on_created(self, event: FileCreatedEvent):
        if event.is_directory:
            return
        path = event.src_path
        ext = Path(path).suffix.lower()
        if ext not in VIDEO_EXTENSIONS:
            return
        if path in self._pending:
            return

        self._pending.add(path)
        log.info("Detected new file: %s — waiting for write to finish", path)

        # Wait for file to finish writing in a background thread
        thread = threading.Thread(
            target=self._wait_and_notify, args=(path,), daemon=True
        )
        thread.start()

    def _wait_and_notify(self, path: str):
        """Wait until file size stabilizes, then notify callback."""
        try:
            prev_size = -1
            while True:
                try:
                    current_size = os.path.getsize(path)
                except OSError:
                    log.warning("File disappeared: %s", path)
                    self._pending.discard(path)
                    return

                if current_size == prev_size and current_size > 0:
                    break
                prev_size = current_size
                time.sleep(FILE_STABLE_SECONDS)

            log.info("File ready: %s (%d bytes)", path, current_size)
            self._on_new_file(path)
        finally:
            self._pending.discard(path)


class InboxWatcher:
    """
    Watches the longform/inbox/ directory for new video files.

    When a new file is detected and fully written, calls the on_new_file callback
    with the file path. The callback is responsible for moving the file and
    creating a batch job.
    """

    def __init__(self, inbox_path: str, on_new_file: Callable[[str], None]):
        self.inbox_path = inbox_path
        self._on_new_file = on_new_file
        self._observer: Optional[Observer] = None
        self._running = False

    def start(self):
        """Start watching the inbox directory."""
        if self._running:
            log.warning("Watcher already running")
            return

        Path(self.inbox_path).mkdir(parents=True, exist_ok=True)

        handler = _InboxHandler(self._on_new_file)
        self._observer = Observer()
        self._observer.schedule(handler, self.inbox_path, recursive=False)
        self._observer.start()
        self._running = True
        log.info("Inbox watcher started: %s", self.inbox_path)

    def stop(self):
        """Stop watching."""
        if self._observer and self._running:
            self._observer.stop()
            self._observer.join(timeout=5)
            self._running = False
            log.info("Inbox watcher stopped")

    @property
    def is_running(self) -> bool:
        return self._running

    def scan_existing(self):
        """Scan inbox for existing files that haven't been processed yet."""
        inbox = Path(self.inbox_path)
        if not inbox.exists():
            return

        for f in inbox.iterdir():
            if f.is_file() and f.suffix.lower() in VIDEO_EXTENSIONS:
                log.info("Found existing file in inbox: %s", f)
                self._on_new_file(str(f))
