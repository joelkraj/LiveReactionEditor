"""
Folder watcher for Shorts Factory batch automation.

Watches the shorts_factory/inbox/ directory for new video files,
waits for them to finish writing, finds a matching marker file
by modification time (within 2 minutes), then queues them for processing.
"""

import os
import time
import logging
import threading
from pathlib import Path
from typing import Callable, Optional, Set

from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler, FileCreatedEvent

log = logging.getLogger(__name__)

VIDEO_EXTENSIONS = {".mp4", ".mkv", ".mov", ".avi", ".webm"}
FILE_STABLE_SECONDS = 2  # Wait for file size to stabilize
MARKER_TIME_WINDOW = 120  # Max seconds between video and marker file mtime


def find_marker_by_time(video_path: str) -> Optional[str]:
    """
    Find a marker file for a video.

    Priority:
      1. Exact name match: {video_stem}_markers.json (used by research auto-slicer)
      2. Time proximity: closest *_markers.json within MARKER_TIME_WINDOW seconds
    """
    video_dir = Path(video_path).parent
    video_stem = Path(video_path).stem

    # 1. Exact name match (research auto-slicer generates these)
    exact_match = video_dir / f"{video_stem}_markers.json"
    if exact_match.is_file():
        log.info("Matched %s -> %s (exact name match)",
                 Path(video_path).name, exact_match.name)
        return str(exact_match)

    # 2. Fall back to time-proximity matching
    video_mtime = os.path.getmtime(video_path)

    candidates = []
    for marker_file in video_dir.glob("*_markers.json"):
        try:
            marker_mtime = marker_file.stat().st_mtime
        except OSError:
            continue
        time_diff = abs(video_mtime - marker_mtime)
        if time_diff <= MARKER_TIME_WINDOW:
            candidates.append((time_diff, marker_file))

    if not candidates:
        log.warning("No marker file within %ds of %s", MARKER_TIME_WINDOW,
                    Path(video_path).name)
        return None

    candidates.sort(key=lambda x: x[0])
    best_diff, best_file = candidates[0]
    log.info("Matched %s -> %s (%.0fs apart)",
             Path(video_path).name, best_file.name, best_diff)
    return str(best_file)


class _SFInboxHandler(FileSystemEventHandler):
    """Watchdog handler that detects new video files in the SF inbox."""

    def __init__(self, on_new_file: Callable[[str, Optional[str]], None]):
        super().__init__()
        self._on_new_file = on_new_file
        self._pending: Set[str] = set()

    def on_created(self, event):
        if event.is_directory:
            return
        path = event.src_path
        ext = Path(path).suffix.lower()
        if ext not in VIDEO_EXTENSIONS:
            return
        if path in self._pending:
            return

        self._pending.add(path)
        log.info("Detected new SF file: %s — waiting for write to finish", path)

        thread = threading.Thread(
            target=self._wait_and_notify, args=(path,), daemon=True
        )
        thread.start()

    def _wait_and_notify(self, path: str):
        """Wait until file size stabilizes, then find marker and notify."""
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

            # Find matching marker file by time proximity
            marker_path = find_marker_by_time(path)
            self._on_new_file(path, marker_path)
        finally:
            self._pending.discard(path)


class SFInboxWatcher:
    """
    Watches the shorts_factory/inbox/ directory for new video files.

    When a new video file is detected and fully written, finds the closest
    marker file by modification time (within 2 minutes) and calls the
    on_new_file callback with (video_path, marker_path).
    """

    def __init__(self, inbox_path: str, on_new_file: Callable[[str, Optional[str]], None]):
        self.inbox_path = inbox_path
        self._on_new_file = on_new_file
        self._observer: Optional[Observer] = None
        self._running = False

    def start(self):
        """Start watching the inbox directory."""
        if self._running:
            log.warning("SF watcher already running")
            return

        Path(self.inbox_path).mkdir(parents=True, exist_ok=True)

        handler = _SFInboxHandler(self._on_new_file)
        self._observer = Observer()
        self._observer.schedule(handler, self.inbox_path, recursive=False)
        self._observer.start()
        self._running = True
        log.info("SF inbox watcher started: %s", self.inbox_path)

    def stop(self):
        """Stop watching."""
        if self._observer and self._running:
            self._observer.stop()
            self._observer.join(timeout=5)
            self._running = False
            log.info("SF inbox watcher stopped")

    @property
    def is_running(self) -> bool:
        return self._running

    def scan_existing(self):
        """Scan inbox for existing video files that haven't been processed yet."""
        inbox = Path(self.inbox_path)
        if not inbox.exists():
            return

        for f in sorted(inbox.iterdir(), key=lambda p: p.stat().st_mtime):
            if f.is_file() and f.suffix.lower() in VIDEO_EXTENSIONS:
                log.info("Found existing SF file in inbox: %s", f)
                marker_path = find_marker_by_time(str(f))
                self._on_new_file(str(f), marker_path)
