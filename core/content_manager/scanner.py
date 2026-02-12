"""
Content Scanner — watches edited/ and exported/ directories for new content.

Discovers finished videos from the long-form editor and Shorts Factory,
probes them with ffprobe for metadata, and inserts them into the CM inventory.
Can run as a one-shot scan or as a continuous watcher using watchdog.
"""

import os
import subprocess
import json
import logging
from pathlib import Path
from typing import Dict, Optional, Tuple

from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler, FileCreatedEvent

from .db import CMDatabase

log = logging.getLogger(__name__)

# Video extensions to detect
VIDEO_EXTENSIONS = {".mp4", ".mkv", ".mov", ".webm", ".avi"}


def _probe_video(file_path: str) -> Tuple[float, int]:
    """Probe a video file for duration and size using ffprobe.

    Returns (duration_seconds, file_size_bytes).
    """
    try:
        cmd = [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration,size",
            "-of", "json",
            file_path,
        ]
        result = subprocess.run(
            cmd, capture_output=True, timeout=30,
        )
        if result.returncode == 0:
            data = json.loads(result.stdout)
            fmt = data.get("format", {})
            duration = float(fmt.get("duration", 0))
            size = int(fmt.get("size", 0))
            return duration, size
    except Exception as e:
        log.warning("ffprobe failed for %s: %s", file_path, e)

    # Fallback: at least get file size from OS
    try:
        size = os.path.getsize(file_path)
    except OSError:
        size = 0
    return 0.0, size


def _classify_source(file_path: str, longs_dir: str, shorts_dir: str) -> Tuple[str, str]:
    """Determine content type and source from the file's parent directory.

    Returns (content_type, source).
    """
    norm = os.path.normpath(file_path).lower()
    if os.path.normpath(longs_dir).lower() in norm:
        return "longform", "editor"
    elif os.path.normpath(shorts_dir).lower() in norm:
        return "short", "shorts_factory"
    else:
        # Guess from duration later; default to short
        return "short", "unknown"


def scan_directories(db: CMDatabase, workspace_path: str) -> int:
    """One-shot scan of edited/ and exported/ directories.

    Discovers new video files and inserts them into the CM inventory.
    Returns the number of new items added.
    """
    longs_dir = os.path.join(workspace_path, "longform", "edited")
    shorts_dir = os.path.join(workspace_path, "shorts_factory", "exported")

    scan_targets = [
        (longs_dir, "longform", "editor"),
        (shorts_dir, "short", "shorts_factory"),
    ]

    new_count = 0

    for directory, content_type, source in scan_targets:
        if not os.path.isdir(directory):
            log.debug("Scan directory does not exist: %s", directory)
            continue

        for entry in os.scandir(directory):
            if not entry.is_file():
                continue
            ext = os.path.splitext(entry.name)[1].lower()
            if ext not in VIDEO_EXTENSIONS:
                continue

            file_path = os.path.normpath(entry.path)

            # Skip if already in inventory
            if db.content_exists(file_path):
                continue

            # Probe for metadata
            duration, size = _probe_video(file_path)

            content_id = db.add_content(
                file_path=file_path,
                file_name=entry.name,
                content_type=content_type,
                source=source,
                duration_seconds=duration,
                file_size_bytes=size,
            )

            if content_id:
                new_count += 1
                log.info("Scanned: %s (%s, %.1fs, %.1fMB)",
                         entry.name, content_type, duration, size / 1_048_576)

    log.info("Scan complete: %d new items added", new_count)
    return new_count


class _NewVideoHandler(FileSystemEventHandler):
    """Watchdog handler that adds new video files to the CM inventory."""

    def __init__(self, db: CMDatabase, longs_dir: str, shorts_dir: str):
        super().__init__()
        self.db = db
        self.longs_dir = longs_dir
        self.shorts_dir = shorts_dir

    def on_created(self, event):
        if not isinstance(event, FileCreatedEvent):
            return

        ext = os.path.splitext(event.src_path)[1].lower()
        if ext not in VIDEO_EXTENSIONS:
            return

        file_path = os.path.normpath(event.src_path)

        # Skip duplicates
        if self.db.content_exists(file_path):
            return

        content_type, source = _classify_source(
            file_path, self.longs_dir, self.shorts_dir,
        )
        duration, size = _probe_video(file_path)
        file_name = os.path.basename(file_path)

        content_id = self.db.add_content(
            file_path=file_path,
            file_name=file_name,
            content_type=content_type,
            source=source,
            duration_seconds=duration,
            file_size_bytes=size,
        )

        if content_id:
            log.info("Watcher detected new content: %s (%s)", file_name, content_type)


class CMContentWatcher:
    """Watches edited/ and exported/ directories for new content using watchdog."""

    def __init__(self, db: CMDatabase, workspace_path: str):
        self.db = db
        self.workspace_path = workspace_path
        self.longs_dir = os.path.join(workspace_path, "longform", "edited")
        self.shorts_dir = os.path.join(workspace_path, "shorts_factory", "exported")
        self._observer: Optional[Observer] = None

    def start(self):
        """Start watching directories."""
        handler = _NewVideoHandler(self.db, self.longs_dir, self.shorts_dir)
        self._observer = Observer()

        for directory in (self.longs_dir, self.shorts_dir):
            if os.path.isdir(directory):
                self._observer.schedule(handler, directory, recursive=False)
                log.info("CM watcher watching: %s", directory)
            else:
                log.warning("CM watcher skipping missing dir: %s", directory)

        self._observer.start()
        log.info("CM content watcher started")

    def stop(self):
        """Stop watching."""
        if self._observer:
            self._observer.stop()
            self._observer.join(timeout=5)
            self._observer = None
            log.info("CM content watcher stopped")

    def scan_existing(self) -> int:
        """Run a one-shot scan of existing files."""
        return scan_directories(self.db, self.workspace_path)
