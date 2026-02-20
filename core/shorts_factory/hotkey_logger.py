"""
Hotkey logger for Shorts Factory recording sessions.

Runs as a standalone background process during recording.
Listens for:
  - '1': Start reaction marker
  - '2': End reaction marker
  - 'r': Set recording start offset
  - 's': Stop logger

Writes timestamped markers to a JSON file.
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

# Platform hotkeys → platform string
PLATFORM_KEYS = {
    "1": "yt",
    "3": "reddit",
    "4": "twitter",
    "5": "tiktok",
    "6": "generic",
}
DEFAULT_PLATFORM = "yt"


def _create_marker_file(marker_path: str, video_file: str = "") -> Dict[str, Any]:
    """Create a new marker file with metadata."""
    data = {
        "video_file": video_file,
        "session_start": time.time(),
        "recording_start_offset": 0.0,
        "markers": [],
    }
    with open(marker_path, "w") as f:
        json.dump(data, f, indent=2)
    return data


def _append_marker(marker_path: str, marker_type: str, timestamp: float,
                   platform: str = ""):
    """Append a marker to the marker file."""
    try:
        with open(marker_path, "r") as f:
            data = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        data = {"video_file": "", "session_start": time.time(), "markers": []}

    marker = {
        "type": marker_type,
        "time": timestamp,
        "wall_clock": time.time(),
    }
    if platform:
        marker["platform"] = platform
    data["markers"].append(marker)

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
      - Start (1) opens a region
      - End (2) closes it
      - If Start appears without prior End, auto-close previous region
      - Unpaired trailing Start gets no end (handled by audio fallback)
      - platform field is carried from the start marker (default: 'yt')

    Returns list of {start, end, platform} dicts.
    """
    pairs = []
    current_start = None
    current_platform = DEFAULT_PLATFORM

    for marker in sorted(markers, key=lambda m: m["time"]):
        mtype = marker["type"]
        mtime = marker["time"]

        if mtype == MARK_START:
            # Auto-close previous if still open
            if current_start is not None:
                pairs.append({"start": current_start, "end": None,
                              "platform": current_platform})
            current_start = mtime
            current_platform = marker.get("platform", DEFAULT_PLATFORM)

        elif mtype == MARK_END:
            if current_start is not None:
                pairs.append({"start": current_start, "end": mtime,
                              "platform": current_platform})
                current_start = None
                current_platform = DEFAULT_PLATFORM
            # Orphan end marker — ignore

    # Trailing start without end
    if current_start is not None:
        pairs.append({"start": current_start, "end": None,
                     "platform": current_platform})

    return pairs


def run_hotkey_logger(marker_path: str, video_file: str = ""):
    """
    Run the hotkey listener. Blocks until Stop(s) or Ctrl+C.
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
    print("  Controls: 1=YT  3=Reddit  4=Twitter  5=TikTok  6=Generic  |  2=End  r=RecStart  s=Stop")

    # Debounce to prevent duplicate key presses
    last_key_time = {"start": 0, "end": 0, "rec_start": 0}
    DEBOUNCE_MS = 200

    # Track state to prevent orphan end markers
    has_active_start = False
    current_platform = DEFAULT_PLATFORM

    def on_start(plat: str):
        nonlocal has_active_start, current_platform
        now = time.time()
        if now - last_key_time["start"] < DEBOUNCE_MS / 1000:
            return
        last_key_time["start"] = now
        elapsed = now - start_time
        current_platform = plat
        _append_marker(marker_path, MARK_START, elapsed, platform=plat)
        has_active_start = True
        print(f"  ▶ START @ {elapsed:.1f}s  [{plat}]")

    def on_end():
        nonlocal has_active_start
        now = time.time()
        if now - last_key_time["end"] < DEBOUNCE_MS / 1000:
            return
        # Ignore orphan end markers (no matching start)
        if not has_active_start:
            print(f"  ⚠️  END ignored (no active start - did you press '2' twice?)")
            return
        last_key_time["end"] = now
        elapsed = now - start_time
        _append_marker(marker_path, MARK_END, elapsed)
        has_active_start = False
        print(f"  ⏹ END   @ {elapsed:.1f}s")

    def on_set_recording_start():
        now = time.time()
        if now - last_key_time["rec_start"] < DEBOUNCE_MS / 1000:
            return
        last_key_time["rec_start"] = now
        elapsed = now - start_time
        try:
            with open(marker_path, "r") as f:
                data = json.load(f)
            data["recording_start_offset"] = elapsed
            with open(marker_path, "w") as f:
                json.dump(data, f, indent=2)
            print(f"  📹 Recording start set @ {elapsed:.1f}s")
        except Exception as e:
            print(f"  ERROR: Failed to set recording offset: {e}")

    def on_stop_logger():
        print("\nHotkey logger stopped by user.")
        raise KeyboardInterrupt()

    # Platform hotkeys: 1=yt, 3=reddit, 4=twitter, 5=tiktok, 6=generic
    # Key 2 is always END
    for key, plat in PLATFORM_KEYS.items():
        keyboard.on_press_key(key, lambda _, p=plat: on_start(p))
    keyboard.on_press_key("2", lambda _: on_end())
    keyboard.on_press_key("r", lambda _: on_set_recording_start())
    keyboard.on_press_key("s", lambda _: on_stop_logger())

    try:
        keyboard.wait()
    except KeyboardInterrupt:
        print("\nHotkey logger stopped.")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Shorts Factory Hotkey Logger")
    parser.add_argument("--marker-file", required=True, help="Path to marker JSON file")
    parser.add_argument("--video-file", default="", help="Associated video file path")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO)
    run_hotkey_logger(args.marker_file, args.video_file)
