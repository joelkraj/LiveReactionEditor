"""
Session Watcher — detects OBS video + marker file pairs in research/sessions/
and triggers the Auto-Slicer.

Watches the research/sessions/ directory for new video files. When a video
lands alongside a matching marker file, waits for the video to finish writing,
then kicks off slice_session() automatically.

Marker file matching uses the same proximity-based logic as the Shorts Factory
watcher: closest *_markers.json within 2 minutes of the video mtime.
"""

import os
import time
import logging
import threading
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Set

from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler, FileCreatedEvent

log = logging.getLogger(__name__)

VIDEO_EXTENSIONS = {".mp4", ".mkv", ".mov", ".avi", ".webm"}
FILE_STABLE_SECONDS = 3  # Wait for file size to stabilize (OBS writes can be slow)
MARKER_TIME_WINDOW = 300  # 5 minutes — research sessions are longer than SF sessions


def find_research_marker(video_path: str) -> Optional[str]:
    """Find a research marker file matching a video by time proximity.

    Looks for *_markers.json or *_session.json files in the same directory,
    within MARKER_TIME_WINDOW seconds of the video's modification time.
    """
    video_mtime = os.path.getmtime(video_path)
    video_dir = Path(video_path).parent

    candidates = []
    for pattern in ("*_markers.json", "*_session.json"):
        for marker_file in video_dir.glob(pattern):
            try:
                marker_mtime = marker_file.stat().st_mtime
            except OSError:
                continue
            time_diff = abs(video_mtime - marker_mtime)
            if time_diff <= MARKER_TIME_WINDOW:
                candidates.append((time_diff, marker_file))

    if not candidates:
        log.info("No marker file within %ds of %s", MARKER_TIME_WINDOW,
                 Path(video_path).name)
        return None

    candidates.sort(key=lambda x: x[0])
    best_diff, best_file = candidates[0]
    log.info("Matched %s → %s (%.0fs apart)",
             Path(video_path).name, best_file.name, best_diff)
    return str(best_file)


def _is_research_marker(marker_path: str) -> bool:
    """Check if a marker file is a research session marker (not Shorts Factory)."""
    try:
        import json
        with open(marker_path, "r") as f:
            data = json.load(f)
        session_type = data.get("session_type", "")
        return session_type.startswith("research_")
    except Exception:
        return False


class _SessionHandler(FileSystemEventHandler):
    """Watchdog handler that detects new video files in research/sessions/."""

    def __init__(self, on_session_ready: Callable[[str, str], None]):
        super().__init__()
        self._on_session_ready = on_session_ready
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
        log.info("Detected new research video: %s — waiting for write to finish", path)

        thread = threading.Thread(
            target=self._wait_and_process, args=(path,), daemon=True
        )
        thread.start()

    def _wait_and_process(self, video_path: str):
        """Wait for file to stabilize, find marker, and trigger slicer."""
        try:
            prev_size = -1
            while True:
                try:
                    current_size = os.path.getsize(video_path)
                except OSError:
                    log.warning("Video file disappeared: %s", video_path)
                    self._pending.discard(video_path)
                    return

                if current_size == prev_size and current_size > 0:
                    break
                prev_size = current_size
                time.sleep(FILE_STABLE_SECONDS)

            log.info("Video ready: %s (%d MB)",
                     video_path, current_size // (1024 * 1024))

            # Find matching marker file
            marker_path = find_research_marker(video_path)
            if not marker_path:
                log.warning("No marker file found for %s — cannot auto-slice",
                            video_path)
                return

            # Verify it's a research marker (not a stray SF marker)
            if not _is_research_marker(marker_path):
                log.info("Marker %s is not a research session — skipping",
                         marker_path)
                return

            self._on_session_ready(video_path, marker_path)
        finally:
            self._pending.discard(video_path)


class ResearchSessionWatcher:
    """Watches research/sessions/ for new OBS recordings and auto-slices them.

    When a video + marker pair is detected, triggers the auto-slicer
    to split the recording into individual reaction files.
    """

    def __init__(
        self,
        workspace_path: str,
        sessions_dir: Optional[str] = None,
        on_slice_complete: Optional[Callable[[Dict[str, Any]], None]] = None,
    ):
        self.workspace_path = workspace_path
        self.sessions_dir = sessions_dir or os.path.join(
            workspace_path, "research", "sessions"
        )
        self._on_slice_complete = on_slice_complete
        self._observer: Optional[Observer] = None
        self._running = False

    def _handle_session(self, video_path: str, marker_path: str):
        """Called when a video + marker pair is ready. Runs the auto-slicer."""
        log.info("Auto-slicing session: %s + %s",
                 Path(video_path).name, Path(marker_path).name)

        try:
            from .auto_slicer import slice_from_paths

            result = slice_from_paths(
                video_path=video_path,
                marker_path=marker_path,
                workspace_path=self.workspace_path,
            )

            log.info("Auto-slice complete: %d sliced, %d skipped, %d failed",
                     result.get("sliced", 0),
                     result.get("skipped", 0),
                     result.get("failed", 0))

            if self._on_slice_complete:
                self._on_slice_complete(result)

        except Exception as e:
            log.error("Auto-slice failed: %s", e, exc_info=True)

    def start(self):
        """Start watching the sessions directory."""
        if self._running:
            log.warning("Research session watcher already running")
            return

        Path(self.sessions_dir).mkdir(parents=True, exist_ok=True)

        handler = _SessionHandler(self._handle_session)
        self._observer = Observer()
        self._observer.schedule(handler, self.sessions_dir, recursive=False)
        self._observer.start()
        self._running = True
        log.info("Research session watcher started: %s", self.sessions_dir)

    def stop(self):
        """Stop watching."""
        if self._observer and self._running:
            self._observer.stop()
            self._observer.join(timeout=5)
            self._running = False
            log.info("Research session watcher stopped")

    @property
    def is_running(self) -> bool:
        return self._running

    def scan_existing(self):
        """Scan sessions dir for existing video files that haven't been processed."""
        sessions_dir = Path(self.sessions_dir)
        if not sessions_dir.exists():
            return

        for f in sorted(sessions_dir.iterdir(), key=lambda p: p.stat().st_mtime):
            if f.is_file() and f.suffix.lower() in VIDEO_EXTENSIONS:
                marker_path = find_research_marker(str(f))
                if marker_path and _is_research_marker(marker_path):
                    log.info("Found existing unprocessed session: %s", f.name)
                    self._handle_session(str(f), marker_path)
