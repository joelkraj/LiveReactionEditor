"""
Auto-Slicer — reads research session marker files and losslessly splits
the raw OBS recording into individual reaction files per candidate.

Pipeline:
  1. Read marker file, parse start/end pairs via parse_research_marker_pairs().
  2. Apply recording_start_offset to align hotkey timestamps with video time.
  3. For each kept pair, run lossless FFmpeg split with candidate_id in filename.
  4. Route longform slices → longform/research_inbox/
     Route shorts slices  → shorts_factory/research_inbox/
  5. Skip markers → log 'skipped' feedback to cm_research_feedback.
  6. Update cm_recording_sessions with slice results.
"""

import json
import logging
import os
import subprocess
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

log = logging.getLogger(__name__)


def _ffmpeg_split(
    input_path: str,
    output_path: str,
    start_seconds: float,
    end_seconds: Optional[float] = None,
) -> bool:
    """Lossless FFmpeg split of a segment from the input video.

    Uses stream copy (-c copy) for speed (~60s for a 3-hour recording).
    """
    cmd = [
        "ffmpeg", "-y",
        "-i", input_path,
        "-ss", f"{start_seconds:.3f}",
    ]
    if end_seconds is not None:
        cmd.extend(["-to", f"{end_seconds:.3f}"])
    cmd.extend([
        "-c", "copy",
        "-avoid_negative_ts", "make_zero",
        output_path,
    ])

    try:
        result = subprocess.run(
            cmd, capture_output=True, timeout=120,
        )
        if result.returncode != 0:
            stderr = result.stderr.decode(errors="replace")[:500]
            log.error("FFmpeg split failed for %s: %s", output_path, stderr)
            return False
        return True
    except subprocess.TimeoutExpired:
        log.error("FFmpeg split timed out for %s", output_path)
        return False
    except Exception as e:
        log.error("FFmpeg split error: %s", e)
        return False


def slice_session(
    video_path: str,
    marker_path: str,
    workspace_path: str,
    db=None,
    config: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Slice a research session recording into individual reaction files.

    Args:
        video_path: Path to the raw OBS recording.
        marker_path: Path to the research session marker JSON file.
        workspace_path: Root workspace path (ContentBot/).
        db: Optional CMDatabase instance for feedback logging.
        config: Optional config dict (research.session section).

    Returns:
        Dict with slice results: {session_id, sliced, skipped, failed, output_files}.
    """
    from .research_hotkey_logger import parse_research_marker_pairs, load_session

    # Load session data
    session_data = load_session(marker_path)
    markers = session_data.get("markers", [])
    offset = session_data.get("recording_start_offset", 0.0)
    session_type = session_data.get("session_type", "research_longform")
    candidate_queue = session_data.get("candidate_queue", [])

    # Build candidate lookup for metadata
    candidate_map = {
        c["candidate_id"]: c for c in candidate_queue if "candidate_id" in c
    }

    # Determine output directory from session type
    cfg = config or {}
    if "longform" in session_type:
        slice_subdir = cfg.get("longform_slice_dir", "longform/research_inbox")
    else:
        slice_subdir = cfg.get("shorts_slice_dir", "shorts_factory/research_inbox")

    output_dir = os.path.join(workspace_path, slice_subdir)
    Path(output_dir).mkdir(parents=True, exist_ok=True)

    # Parse marker pairs
    pairs = parse_research_marker_pairs(markers)

    session_id = uuid.uuid4().hex[:8]
    results = {
        "session_id": session_id,
        "session_type": session_type,
        "video_path": video_path,
        "marker_path": marker_path,
        "sliced": 0,
        "skipped": 0,
        "failed": 0,
        "output_files": [],
        "skipped_candidates": [],
    }

    for pair in pairs:
        cid = pair.get("candidate_id", "")

        # Handle skip markers
        if pair.get("skipped"):
            results["skipped"] += 1
            results["skipped_candidates"].append(cid)
            # Log skip feedback to DB
            if db and cid:
                _log_feedback(db, cid, "skipped")
                _update_candidate_status(db, cid, "rejected")
            continue

        # Kept pair — slice it
        start = pair.get("start")
        end = pair.get("end")

        if start is None:
            continue

        # Apply recording_start_offset: marker times are relative to logger start,
        # video times are relative to OBS recording start.
        # video_time = marker_time - recording_start_offset
        video_start = max(0.0, start - offset)
        video_end = (end - offset) if end is not None else None

        # Build output filename: {candidate_id}_reaction.mp4
        safe_cid = cid if cid else uuid.uuid4().hex[:8]
        output_name = f"{safe_cid}_reaction.mp4"
        output_path = os.path.join(output_dir, output_name)

        # Handle filename collision
        counter = 1
        while os.path.exists(output_path):
            output_name = f"{safe_cid}_reaction_{counter}.mp4"
            output_path = os.path.join(output_dir, output_name)
            counter += 1

        log.info("Slicing %s → %s (%.1f - %s)",
                 cid[:8] if cid else "???",
                 output_name,
                 video_start,
                 f"{video_end:.1f}" if video_end else "EOF")

        success = _ffmpeg_split(video_path, output_path, video_start, video_end)

        if success:
            results["sliced"] += 1
            results["output_files"].append({
                "candidate_id": cid,
                "output_path": output_path,
                "start": video_start,
                "end": video_end,
            })

            # For shorts sessions, generate a synthetic companion marker file
            # so the SF pipeline (which expects video + marker pairs) can process it
            if "shorts" in session_type:
                _generate_synthetic_markers(output_path, video_start, video_end)

            # Log feedback + update candidate status
            if db and cid:
                _log_feedback(db, cid, "reacted")
                _update_candidate_status(db, cid, "recorded")
        else:
            results["failed"] += 1

    log.info("Session %s: %d sliced, %d skipped, %d failed",
             session_id, results["sliced"], results["skipped"], results["failed"])

    # Update recording session in DB
    if db:
        _save_session_record(db, session_id, session_type, video_path,
                             marker_path, results, candidate_queue)

    return results


def _generate_synthetic_markers(
    video_path: str,
    original_start: float,
    original_end: Optional[float],
):
    """Generate a synthetic companion marker file for a pre-split shorts clip.

    The Shorts Factory pipeline expects a video + *_markers.json pair.
    Research shorts are already pre-split by the auto-slicer, so each clip
    needs a synthetic marker file with a single start/end pair covering
    the entire clip duration.

    The marker file is named {video_stem}_markers.json (matching the
    exact pattern that find_marker_file() and find_marker_by_time() look for).
    """
    stem = Path(video_path).stem
    marker_path = str(Path(video_path).parent / f"{stem}_markers.json")

    # Calculate clip duration for the end marker
    clip_duration = 0.0
    if original_end is not None and original_start is not None:
        clip_duration = original_end - original_start
    else:
        # Probe the actual file duration
        try:
            probe_cmd = [
                "ffprobe", "-v", "error",
                "-show_entries", "format=duration",
                "-of", "csv=p=0", video_path,
            ]
            result = subprocess.run(probe_cmd, capture_output=True, timeout=15)
            if result.returncode == 0:
                clip_duration = float(result.stdout.decode().strip() or "0")
        except Exception:
            clip_duration = 60.0  # safe fallback

    now = time.time()
    marker_data = {
        "video_file": video_path,
        "session_start": now,
        "recording_start_offset": 0.0,
        "markers": [
            {"type": "start", "time": 0.0, "wall_clock": now},
            {"type": "end", "time": clip_duration, "wall_clock": now + clip_duration},
        ],
    }

    try:
        with open(marker_path, "w") as f:
            json.dump(marker_data, f, indent=2)
        log.info("Generated synthetic markers: %s (%.1fs)",
                 Path(marker_path).name, clip_duration)
    except Exception as e:
        log.warning("Failed to generate synthetic markers for %s: %s",
                    video_path, e)


def _log_feedback(db, candidate_id: str, decision: str):
    """Log feedback entry for a research candidate."""
    try:
        db.add_research_feedback(
            candidate_id=candidate_id,
            feedback_type=decision,
        )
    except Exception as e:
        log.warning("Failed to log feedback for %s: %s", candidate_id, e)


def _update_candidate_status(db, candidate_id: str, status: str):
    """Update a research candidate's status."""
    try:
        db.update_research_candidate(candidate_id, status=status)
    except Exception as e:
        log.warning("Failed to update candidate %s status: %s", candidate_id, e)


def _save_session_record(
    db,
    session_id: str,
    session_type: str,
    video_path: str,
    marker_path: str,
    results: Dict[str, Any],
    candidate_queue: List[Dict[str, Any]],
):
    """Save a recording session record to the DB."""
    try:
        status = "complete" if results["failed"] == 0 else "failed"
        completed_at = datetime.now(timezone.utc).isoformat()

        existing = None
        if hasattr(db, "get_research_session_by_marker"):
            existing = db.get_research_session_by_marker(marker_path)

        if existing:
            db.update_research_session(
                existing["id"],
                video_file_path=video_path,
                candidate_count=len(candidate_queue),
                kept_count=results["sliced"],
                skipped_count=results["skipped"],
                status=status,
                completed_at=completed_at,
            )
        else:
            sid = db.create_research_session(
                session_type=session_type,
                marker_file_path=marker_path,
                video_file_path=video_path,
            )
            db.update_research_session(
                sid,
                candidate_count=len(candidate_queue),
                kept_count=results["sliced"],
                skipped_count=results["skipped"],
                status=status,
                completed_at=completed_at,
            )
    except Exception as e:
        log.warning("Failed to save session record: %s", e)


# ---------------------------------------------------------------------------
# Convenience: slice from CLI
# ---------------------------------------------------------------------------

def slice_from_paths(
    video_path: str,
    marker_path: str,
    workspace_path: str,
    db_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Convenience wrapper that opens DB and loads config automatically."""
    from .db import CMDatabase

    db = None
    if db_path:
        db = CMDatabase(db_path)
    else:
        # Try to find lre.db in workspace
        candidate_db = os.path.join(workspace_path, "lre.db")
        if os.path.isfile(candidate_db):
            db = CMDatabase(candidate_db)

    # Load session config from config.defaults.yaml
    config = {}
    config_path = os.path.join(workspace_path, "config.defaults.yaml")
    if not os.path.isfile(config_path):
        # Try parent dir (workspace may be ContentBot/ inside project)
        config_path = os.path.join(os.path.dirname(workspace_path), "config.defaults.yaml")

    if os.path.isfile(config_path):
        try:
            import yaml
            with open(config_path) as f:
                full_config = yaml.safe_load(f) or {}
            config = full_config.get("research", {}).get("session", {})
        except Exception:
            pass

    return slice_session(video_path, marker_path, workspace_path, db, config)


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Research Auto-Slicer")
    parser.add_argument("--video", required=True, help="Path to raw OBS recording")
    parser.add_argument("--markers", required=True, help="Path to session marker JSON")
    parser.add_argument("--workspace", required=True, help="Workspace root path")
    parser.add_argument("--db", default=None, help="Path to lre.db (optional)")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    result = slice_from_paths(args.video, args.markers, args.workspace, args.db)
    print(json.dumps(result, indent=2, default=str))
