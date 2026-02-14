"""
Research Hotkey Logger — extends the Shorts Factory hotkey_logger with candidate_id context.

Runs as a standalone background process during research recording sessions.
Listens for keypresses and writes timestamped markers to a JSON file,
each marker tagged with the currently-active candidate_id.

Hotkeys:
  1 = Mark start of reaction (kept segment begin)
  2 = Mark end of reaction (kept segment end)
  3 = Skip current candidate (logs skip marker, advances queue)
  r = Set recording start offset (syncs hotkey time → video time)
  s = Stop logger

Usage:
    python -m core.content_manager.research_hotkey_logger \
        --marker-file session_markers.json \
        --queue-file candidate_queue.json \
        --session-type research_longform
"""

import json
import logging
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

log = logging.getLogger(__name__)

# Marker types
MARK_START = "start"
MARK_END = "end"
MARK_SKIP = "skip"


def _create_session_file(
    marker_path: str,
    session_type: str = "research_longform",
    candidate_queue: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Create a new research session marker file with candidate queue metadata."""
    data = {
        "video_file": "",
        "session_start": time.time(),
        "recording_start_offset": 0.0,
        "session_type": session_type,
        "candidate_queue": candidate_queue or [],
        "current_candidate_index": 0,
        "markers": [],
    }
    Path(marker_path).parent.mkdir(parents=True, exist_ok=True)
    with open(marker_path, "w") as f:
        json.dump(data, f, indent=2)
    return data


def _read_session(marker_path: str) -> Dict[str, Any]:
    """Read the current session file."""
    try:
        with open(marker_path, "r") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {"markers": [], "candidate_queue": [], "current_candidate_index": 0}


def _write_session(marker_path: str, data: Dict[str, Any]):
    """Write the session file."""
    with open(marker_path, "w") as f:
        json.dump(data, f, indent=2)


def _get_current_candidate_id(data: Dict[str, Any]) -> str:
    """Get the candidate_id for the currently active queue item."""
    queue = data.get("candidate_queue", [])
    idx = data.get("current_candidate_index", 0)
    if 0 <= idx < len(queue):
        return queue[idx].get("candidate_id", "")
    return ""


def _advance_queue(marker_path: str) -> Optional[Dict[str, Any]]:
    """Advance to the next candidate in the queue. Returns new current candidate or None."""
    data = _read_session(marker_path)
    queue = data.get("candidate_queue", [])
    idx = data.get("current_candidate_index", 0) + 1
    data["current_candidate_index"] = idx
    _write_session(marker_path, data)

    if idx < len(queue):
        return queue[idx]
    return None


def load_markers(marker_path: str) -> List[Dict[str, Any]]:
    """Load markers from a research session marker file."""
    data = _read_session(marker_path)
    return data.get("markers", [])


def load_session(marker_path: str) -> Dict[str, Any]:
    """Load the full session data including queue and markers."""
    return _read_session(marker_path)


def parse_research_marker_pairs(
    markers: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Parse research markers into start/end pairs with candidate_id context.

    Rules:
      - start opens a region (tagged with candidate_id)
      - end closes it
      - skip markers are returned separately (no start/end pair)
      - If start appears without prior end, auto-close previous region

    Returns list of:
      {"start": float, "end": float|None, "candidate_id": str, "skipped": False}
      {"start": None, "end": None, "candidate_id": str, "skipped": True}
    """
    pairs = []
    current_start = None
    current_candidate = ""

    for marker in sorted(markers, key=lambda m: m["time"]):
        mtype = marker["type"]
        mtime = marker["time"]
        cid = marker.get("candidate_id", "")

        if mtype == MARK_SKIP:
            # Close any open region first
            if current_start is not None:
                pairs.append({
                    "start": current_start,
                    "end": None,
                    "candidate_id": current_candidate,
                    "skipped": False,
                })
                current_start = None
            # Log the skip
            pairs.append({
                "start": None,
                "end": None,
                "candidate_id": cid,
                "skipped": True,
            })
            continue

        if mtype == MARK_START:
            # Auto-close previous if still open
            if current_start is not None:
                pairs.append({
                    "start": current_start,
                    "end": None,
                    "candidate_id": current_candidate,
                    "skipped": False,
                })
            current_start = mtime
            current_candidate = cid

        elif mtype == MARK_END:
            if current_start is not None:
                pairs.append({
                    "start": current_start,
                    "end": mtime,
                    "candidate_id": current_candidate or cid,
                    "skipped": False,
                })
                current_start = None
                current_candidate = ""

    # Trailing start without end
    if current_start is not None:
        pairs.append({
            "start": current_start,
            "end": None,
            "candidate_id": current_candidate,
            "skipped": False,
        })

    return pairs


def build_candidate_queue(
    db,
    mode: str = "longform",
    limit: int = 50,
) -> List[Dict[str, Any]]:
    """Build a candidate queue from the DB for a recording session.

    Pulls candidates with status 'queued' (longform) or 'swipe_file_ready' (shorts),
    ordered by queue_position.

    Returns list of {candidate_id, source_url, title, source_channel, duration_seconds}.
    """
    if mode == "longform":
        status = "queued"
    else:
        status = "swipe_file_ready"

    candidates = db.list_research_candidates(status=status, limit=limit)

    # Sort by queue_position (nulls last)
    candidates.sort(key=lambda c: (
        c.get("queue_position") is None,
        c.get("queue_position", 9999),
    ))

    queue = []
    for c in candidates:
        queue.append({
            "candidate_id": c["id"],
            "source_url": c.get("source_url", ""),
            "title": c.get("source_title", ""),
            "source_channel": c.get("source_channel", ""),
            "duration_seconds": c.get("source_duration_seconds", 0),
        })

    return queue


def run_research_hotkey_logger(
    marker_path: str,
    session_type: str = "research_longform",
    candidate_queue: Optional[List[Dict[str, Any]]] = None,
):
    """Run the research hotkey listener. Blocks until stopped.

    Each marker is tagged with the currently-active candidate_id from the queue.
    Press 3 to skip the current candidate and advance to the next.
    """
    try:
        import keyboard
    except ImportError:
        log.error("keyboard package not installed. Run: pip install keyboard")
        print("ERROR: keyboard package required. pip install keyboard", file=sys.stderr)
        sys.exit(1)

    session_data = _create_session_file(marker_path, session_type, candidate_queue)
    start_time = time.time()

    queue = candidate_queue or []
    queue_idx = [0]  # Mutable container for closure

    def _current_cid():
        if 0 <= queue_idx[0] < len(queue):
            return queue[queue_idx[0]].get("candidate_id", "")
        return ""

    def _current_title():
        if 0 <= queue_idx[0] < len(queue):
            return queue[queue_idx[0]].get("title", "?")[:50]
        return "(queue empty)"

    print(f"Research hotkey logger started. Markers → {marker_path}")
    print(f"Session type: {session_type} | Queue: {len(queue)} candidates")
    if queue:
        print(f"  ▸ Now: [{queue_idx[0]+1}/{len(queue)}] {_current_title()}")
    print("  1 = Start  |  2 = End  |  3 = Skip  |  r = Rec start  |  s = Stop")

    last_key_time = {"start": 0, "end": 0, "skip": 0, "rec_start": 0}
    DEBOUNCE_MS = 200

    def _append_marker(marker_type: str, elapsed: float):
        data = _read_session(marker_path)
        data["markers"].append({
            "type": marker_type,
            "time": elapsed,
            "wall_clock": time.time(),
            "candidate_id": _current_cid(),
        })
        _write_session(marker_path, data)

    def on_start():
        now = time.time()
        if now - last_key_time["start"] < DEBOUNCE_MS / 1000:
            return
        last_key_time["start"] = now
        elapsed = now - start_time
        _append_marker(MARK_START, elapsed)
        print(f"  ▶ START @ {elapsed:.1f}s — {_current_cid()[:8]}")

    def on_end():
        now = time.time()
        if now - last_key_time["end"] < DEBOUNCE_MS / 1000:
            return
        last_key_time["end"] = now
        elapsed = now - start_time
        _append_marker(MARK_END, elapsed)
        print(f"  ⏹ END   @ {elapsed:.1f}s — {_current_cid()[:8]}")

    def on_skip():
        now = time.time()
        if now - last_key_time["skip"] < DEBOUNCE_MS / 1000:
            return
        last_key_time["skip"] = now
        elapsed = now - start_time
        cid = _current_cid()
        _append_marker(MARK_SKIP, elapsed)
        print(f"  ⏭ SKIP  @ {elapsed:.1f}s — {cid[:8]}")

        # Advance queue
        queue_idx[0] += 1
        data = _read_session(marker_path)
        data["current_candidate_index"] = queue_idx[0]
        _write_session(marker_path, data)

        if queue_idx[0] < len(queue):
            print(f"  ▸ Now: [{queue_idx[0]+1}/{len(queue)}] {_current_title()}")
        else:
            print("  ▸ Queue complete! Press 's' to stop.")

    def on_set_recording_start():
        now = time.time()
        if now - last_key_time["rec_start"] < DEBOUNCE_MS / 1000:
            return
        last_key_time["rec_start"] = now
        elapsed = now - start_time
        data = _read_session(marker_path)
        data["recording_start_offset"] = elapsed
        _write_session(marker_path, data)
        print(f"  📹 Recording start set @ {elapsed:.1f}s")

    def on_stop_logger():
        print("\nResearch hotkey logger stopped by user.")
        raise KeyboardInterrupt()

    keyboard.on_press_key("1", lambda _: on_start())
    keyboard.on_press_key("2", lambda _: on_end())
    keyboard.on_press_key("3", lambda _: on_skip())
    keyboard.on_press_key("r", lambda _: on_set_recording_start())
    keyboard.on_press_key("s", lambda _: on_stop_logger())

    try:
        keyboard.wait()
    except KeyboardInterrupt:
        print("\nResearch hotkey logger stopped.")


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Research Hotkey Logger")
    parser.add_argument("--marker-file", required=True, help="Path to marker JSON file")
    parser.add_argument("--session-type", default="research_longform",
                        choices=["research_longform", "research_shorts"])
    parser.add_argument("--queue-file", default="",
                        help="Path to JSON file with candidate queue")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO)

    queue = []
    if args.queue_file and os.path.isfile(args.queue_file):
        with open(args.queue_file) as f:
            queue = json.load(f)
        print(f"Loaded {len(queue)} candidates from {args.queue_file}")

    run_research_hotkey_logger(args.marker_file, args.session_type, queue)
