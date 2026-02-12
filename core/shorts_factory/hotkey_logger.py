"""
Hotkey logger for Shorts Factory recording sessions.

Runs as a standalone background process during recording.
Listens for 1 (start reaction) and 2 (end reaction) keypresses
and writes timestamped markers to a JSON file.

Usage:
    python -m core.shorts_factory.hotkey_logger --marker-file session_markers.json

The marker file is read by the clip detector to correlate hotkey
boundaries with audio-detected segments.
"""

import json
import logging
import os
import sys
import time
from pathlib import Path
from typing import List, Dict, Any

log = logging.getLogger(__name__)

# Marker types
MARK_START = "start"
MARK_END = "end"


def _create_marker_file(marker_path: str, video_file: str = "") -> Dict[str, Any]:
    """Create a new marker file with metadata."""
    data = {
        "video_file": video_file,
        "session_start": time.time(),
        "recording_start_offset": 0.0,  # Time from logger start to recording start
        "markers": [],
    }
    with open(marker_path, "w") as f:
        json.dump(data, f, indent=2)
    return data


def _append_marker(marker_path: str, marker_type: str, timestamp: float):
    """Append a marker to the marker file."""
    try:
        with open(marker_path, "r") as f:
            data = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        data = {"video_file": "", "session_start": time.time(), "markers": []}

    data["markers"].append({
        "type": marker_type,
        "time": timestamp,
        "wall_clock": time.time(),
    })

    with open(marker_path, "w") as f:
        json.dump(data, f, indent=2)


def load_markers(marker_path: str) -> List[Dict[str, Any]]:
    """Load markers from a marker file. Returns list of {type, time} dicts."""
    try:
        with open(marker_path, "r") as f:
            data = json.load(f)
        return data.get("markers", [])
    except (FileNotFoundError, json.JSONDecodeError) as e:
        log.warning("Could not load markers from %s: %s", marker_path, e)
        return []


def parse_marker_pairs(markers: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Parse marker list into start/end pairs.

    Rules:
      - F1 (start) opens a region
      - F2 (end) closes it
      - If F1 appears without prior F2, auto-close previous region
      - Unpaired trailing F1 gets no end (handled by audio fallback)

    Returns list of {start: float, end: float | None} dicts.
    """
    pairs = []
    current_start = None

    for marker in sorted(markers, key=lambda m: m["time"]):
        mtype = marker["type"]
        mtime = marker["time"]

        if mtype == MARK_START:
            # Auto-close previous if still open
            if current_start is not None:
                pairs.append({"start": current_start, "end": None})
            current_start = mtime

        elif mtype == MARK_END:
            if current_start is not None:
                pairs.append({"start": current_start, "end": mtime})
                current_start = None
            # Orphan end marker — ignore

    # Trailing start without end
    if current_start is not None:
        pairs.append({"start": current_start, "end": None})

    return pairs


def run_hotkey_logger(marker_path: str, video_file: str = ""):
    """
    Run the hotkey listener. Blocks until Ctrl+C or process kill.

    Records elapsed time since start (not wall clock) so timestamps
    align with video position. Press 'r' to set recording start offset.
    """
    try:
        import keyboard
    except ImportError:
        log.error("keyboard package not installed. Run: pip install keyboard")
        print("ERROR: keyboard package required. pip install keyboard", file=sys.stderr)
        sys.exit(1)

    _create_marker_file(marker_path, video_file)
    start_time = time.time()
    print(f"Hotkey logger started. Markers → {marker_path}")
    print("  1 = Start reaction  |  2 = End reaction  |  r = Set recording start |  s = Stop logger |  Ctrl+C = Stop")

    # Debounce to prevent duplicate key presses
    last_key_time = {"start": 0, "end": 0, "rec_start": 0}
    DEBOUNCE_MS = 200  # 200ms debounce

    def on_start():
        now = time.time()
        if now - last_key_time["start"] < DEBOUNCE_MS / 1000:
            return
        last_key_time["start"] = now
        elapsed = now - start_time
        _append_marker(marker_path, MARK_START, elapsed)
        print(f"  ▶ START @ {elapsed:.1f}s")

    def on_end():
        now = time.time()
        if now - last_key_time["end"] < DEBOUNCE_MS / 1000:
            return
        last_key_time["end"] = now
        elapsed = now - start_time
        _append_marker(marker_path, MARK_END, elapsed)
        print(f"  ⏹ END   @ {elapsed:.1f}s")

    def on_set_recording_start():
        now = time.time()
        if now - last_key_time["rec_start"] < DEBOUNCE_MS / 1000:
            return
        last_key_time["rec_start"] = now
        elapsed = now - start_time
        # Update recording_start_offset in the marker file
        try:
            with open(marker_path, "r") as f:
                data = json.load(f)
            data["recording_start_offset"] = elapsed
            with open(marker_path, "w") as f:
                json.dump(data, f, indent=2)
            print(f"  📹 Recording start set @ {elapsed:.1f}s (all markers will be adjusted)")
        except Exception as e:
            print(f"  ERROR: Failed to set recording offset: {e}")

    def on_stop_logger():
        print("\nHotkey logger stopped by user.")
        raise KeyboardInterrupt()

    keyboard.on_press_key("1", lambda _: on_start())
    keyboard.on_press_key("2", lambda _: on_end())
    keyboard.on_press_key("r", lambda _: on_set_recording_start())
    keyboard.on_press_key("s", lambda _: on_stop_logger())

    try:
        keyboard.wait()  # Block forever until killed
    except KeyboardInterrupt:
        print("\nHotkey logger stopped.")


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Shorts Factory Hotkey Logger")
    parser.add_argument("--marker-file", required=True, help="Path to marker JSON file")
    parser.add_argument("--video-file", default="", help="Associated video file path")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO)
    run_hotkey_logger(args.marker_file, args.video_file)
