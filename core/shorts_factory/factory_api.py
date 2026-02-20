"""
Shorts Factory API — CLI entry point for session analysis and clip export.

Spawned as a subprocess by Tauri (same pattern as batch_api.py / editor_api.py).
Communicates progress via JSON lines on stdout.

Commands:
  analyze_session  — Ingest video, detect clips, store in DB
  export_clips     — Export selected clips as 9:16 shorts
  list_sessions    — List all sessions
  get_clips        — Get clips for a session
  delete_session   — Remove session and its clips
"""

import argparse
import json
import logging
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import List

log = logging.getLogger(__name__)


def _emit(event_type: str, data: dict):
    """Print a JSON event line to stdout for Tauri to capture."""
    print(json.dumps({"type": event_type, **data}), flush=True)


def _get_db(workspace_path: str):
    """Get or create the SFDatabase instance."""
    from .session_db import SFDatabase
    db_path = os.path.join(workspace_path, "lre.db")
    return SFDatabase(db_path)


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

def cmd_analyze_session(
    workspace_path: str,
    video_path: str,
    mic_track: int = 0,
    desktop_track: int = 1,
):
    """
    Full analysis pipeline for a scrolling session.

    1. Probe video
    2. Find marker file
    3. Extract audio RMS timelines
    4. Detect clips (hotkey + audio)
    5. Store session + clips in DB
    """
    from .ingest import probe_video, find_marker_file, validate_session_input
    from .audio_detector import extract_rms_timeline
    from .clip_detector import detect_clips
    from .hotkey_logger import load_markers

    _emit("sf_status", {"stage": "starting", "video": video_path})

    # 1. Validate input
    _emit("sf_progress", {"percent": 5, "stage": "Validating video..."})
    is_valid, msg, probe_info = validate_session_input(video_path)
    if not is_valid:
        _emit("sf_error", {"error": msg})
        return

    total_duration = probe_info["duration"]
    fps = int(probe_info.get("fps", 30))

    # 2. Find marker file and read recording offset
    _emit("sf_progress", {"percent": 10, "stage": "Loading markers..."})
    marker_path = find_marker_file(video_path)
    recording_start_offset = 0.0
    markers = []
    if marker_path:
        markers = load_markers(marker_path)
        # Try to read recording offset from marker file
        try:
            with open(marker_path, "r") as f:
                marker_data = json.load(f)
            recording_start_offset = marker_data.get("recording_start_offset", 0.0)
            log.info("Loaded recording offset: %.1fs", recording_start_offset)
        except Exception as e:
            log.warning("Could not read recording offset: %s", e)
    log.info("Loaded %d markers from %s", len(markers), marker_path or "none")

    # 3. Create session in DB
    db = _get_db(workspace_path)
    session_id = db.create_session(video_path, marker_path)
    db.update_session(session_id, status="analyzing", duration=total_duration)
    _emit("sf_session_created", {"session_id": session_id})

    try:
        # 4. Extract mic RMS
        _emit("sf_progress", {"percent": 20, "stage": "Extracting mic audio..."})
        mic_rms = extract_rms_timeline(video_path, mic_track, fps)
        if not mic_rms:
            raise RuntimeError(f"Failed to extract mic audio from track {mic_track}")

        # 5. Extract desktop RMS
        _emit("sf_progress", {"percent": 40, "stage": "Extracting desktop audio..."})
        desktop_rms = extract_rms_timeline(video_path, desktop_track, fps)
        if not desktop_rms:
            raise RuntimeError(f"Failed to extract desktop audio from track {desktop_track}")

        # 6. Detect clips
        _emit("sf_progress", {"percent": 65, "stage": "Detecting clips..."})
        clips = detect_clips(
            mic_rms=mic_rms,
            desktop_rms=desktop_rms,
            markers=markers,
            total_duration=total_duration,
            fps=fps,
            recording_start_offset=recording_start_offset,
        )

        # 7. Store clips in DB
        _emit("sf_progress", {"percent": 90, "stage": "Saving results..."})
        db.add_clips(session_id, clips)
        db.update_session(
            session_id,
            status="analyzed",
            clip_count=len(clips),
            analyzed_at=datetime.now(timezone.utc).isoformat(),
        )

        _emit("sf_progress", {"percent": 100, "stage": "Analysis complete"})
        _emit("sf_analysis_done", {
            "session_id": session_id,
            "clip_count": len(clips),
            "duration": round(total_duration, 1),
            "markers_loaded": len(markers),
            "clips": clips,
        })

    except Exception as e:
        log.exception("Analysis failed for session %s", session_id)
        db.update_session(session_id, status="failed", error_message=str(e))
        _emit("sf_error", {"session_id": session_id, "error": str(e)})



def cmd_refine_session(workspace_path: str, session_id: str):
    """
    Run Vision LLM pass on the session's clips to detect optimal crop regions.
    """
    from core.video.shorts_vision import run_vision_pass, apply_vision_results
    db = _get_db(workspace_path)
    session = db.get_session(session_id)
    if not session:
        _emit("sf_error", {"error": f"Session {session_id} not found"})
        return
    clips = db.get_clips(session_id)
    if not clips:
        _emit("sf_error", {"error": "No clips found for session"})
        return
    video_path = session["file_path"]
    if not Path(video_path).is_file():
         # Try processed path
        processed = Path(workspace_path) / "shorts_factory" / "processed" / Path(video_path).name
        if processed.is_file():
            video_path = str(processed)
        else:
            _emit("sf_error", {"error": f"Video not found: {video_path}"})
            return
    _emit("sf_status", {"stage": "refining", "clip_count": len(clips)})
    
    # Run vision pass
    try:
        # We assume standard 1080p source or 4k (3840x1080) source. 
        # Vision pass handles frame extraction.
        # Format clips for vision pass (needs 'segments' or clip_start/end)
        # Our clips dict has clip_start/clip_end.
        vision_results = run_vision_pass(video_path, clips)
        
        if vision_results:
            enriched_clips = apply_vision_results(clips, vision_results)
            
            # Update DB
            count = 0
            for clip in enriched_clips:
                if "desktop_crop" in clip:
                    db.update_clip(clip["id"], desktop_crop=clip["desktop_crop"])
                    count += 1
            
            _emit("sf_refined", {"updated_clips": count})
            log.info("Refined %d clips with vision data", count)
        else:
            _emit("sf_error", {"error": "Vision pass returned no results"})
    except Exception as e:
        log.exception("Refinement failed")
        _emit("sf_error", {"error": str(e)})


def cmd_export_clips(
    workspace_path: str,
    session_id: str,
    clip_ids: List[str],
    mic_track: int = 0,
    desktop_track: int = 1,
    mic_volume: float = 1.0,
    desktop_volume: float = 0.8,
    enable_captions: bool = False,
    enable_face_zoom: bool = False,
    auto_detect_player: bool = False,
    caption_font_size: int = 80,
    caption_font_name: str = "Komika Axis",
    whisper_model_size: str = "base",
):
    """Export selected clips from a session as 9:16 shorts."""
    from .compositor import export_clips_batch

    db = _get_db(workspace_path)
    session = db.get_session(session_id)
    if not session:
        _emit("sf_error", {"error": f"Session {session_id} not found"})
        return

    clips = db.get_clips_by_ids(clip_ids)
    if not clips:
        _emit("sf_error", {"error": "No clips found for the given IDs"})
        return

    video_path = session["file_path"]
    if not Path(video_path).is_file():
        processed_candidate = (Path(workspace_path) / "shorts_factory" /
                               "processed" / Path(video_path).name)
        if processed_candidate.is_file():
            video_path = str(processed_candidate)
            db.update_session(session_id, file_path=video_path)
            log.info("Using processed source for export: %s", video_path)
        else:
            _emit("sf_error", {
                "error": f"Source video not found for session {session_id}: {video_path}"
            })
            return

    output_dir = os.path.join(workspace_path, "shorts_factory", "exported")

    _emit("sf_export_start", {
        "session_id": session_id,
        "clip_count": len(clips),
    })

    db.update_session(session_id, status="exporting")

    results = export_clips_batch(
        video_path=video_path,
        clips=clips,
        output_dir=output_dir,
        session_id=session_id,
        mic_track=mic_track,
        desktop_track=desktop_track,
        mic_volume=mic_volume,
        desktop_volume=desktop_volume,
        enable_captions=enable_captions,
        enable_face_zoom=enable_face_zoom,
        auto_detect_player=auto_detect_player,
        caption_font_size=caption_font_size,
        caption_font_name=caption_font_name,
        whisper_model_size=whisper_model_size,
    )

    # Update clip statuses
    for result in results:
        if result["success"]:
            db.update_clip(result["clip_id"], status="exported", export_path=result["output_path"])
        else:
            db.update_clip(result["clip_id"], status="detected")  # Reset to allow retry

    exported = sum(1 for r in results if r["success"])
    db.update_session(session_id, status="analyzed")  # Reset to analyzed after export

    _emit("sf_export_done", {
        "session_id": session_id,
        "exported": exported,
        "total": len(results),
        "results": results,
    })


def cmd_list_sessions(workspace_path: str):
    """List all sessions."""
    db = _get_db(workspace_path)
    sessions = db.get_all_sessions()
    _emit("sf_sessions", {"sessions": sessions})


def cmd_get_clips(workspace_path: str, session_id: str):
    """Get clips for a session."""
    db = _get_db(workspace_path)
    clips = db.get_clips(session_id)
    _emit("sf_clips", {"session_id": session_id, "clips": clips})


def cmd_delete_session(workspace_path: str, session_id: str):
    """Delete a session and its clips."""
    db = _get_db(workspace_path)
    db.delete_session(session_id)
    _emit("sf_session_deleted", {"session_id": session_id})


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(name)s %(levelname)s %(message)s",
        stream=sys.stderr,
    )

    parser = argparse.ArgumentParser(description="Shorts Factory API")
    sub = parser.add_subparsers(dest="command")

    # analyze_session
    p_analyze = sub.add_parser("analyze_session")
    p_analyze.add_argument("--workspace", required=True)
    p_analyze.add_argument("--video", required=True)
    p_analyze.add_argument("--mic-track", type=int, default=0)
    p_analyze.add_argument("--desktop-track", type=int, default=1)

    # refine_session
    p_refine = sub.add_parser("refine_session")
    p_refine.add_argument("--workspace", required=True)
    p_refine.add_argument("--session-id", required=True)

    # export_clips
    p_export = sub.add_parser("export_clips")
    p_export.add_argument("--workspace", required=True)
    p_export.add_argument("--session-id", required=True)
    p_export.add_argument("--clip-ids", required=True, help="Comma-separated clip IDs")
    p_export.add_argument("--mic-track", type=int, default=0)
    p_export.add_argument("--desktop-track", type=int, default=1)
    p_export.add_argument("--mic-volume", type=float, default=1.0)
    p_export.add_argument("--desktop-volume", type=float, default=0.8)
    p_export.add_argument("--enable-captions", action="store_true", default=False)
    p_export.add_argument("--enable-face-zoom", action="store_true", default=False)
    p_export.add_argument("--auto-detect-player", action="store_true", default=False)
    p_export.add_argument("--caption-font-size", type=int, default=64)
    p_export.add_argument("--caption-font-name", type=str, default="Komika Axis")
    p_export.add_argument("--whisper-model-size", type=str, default="base")

    # list_sessions
    p_list = sub.add_parser("list_sessions")
    p_list.add_argument("--workspace", required=True)

    # get_clips
    p_clips = sub.add_parser("get_clips")
    p_clips.add_argument("--workspace", required=True)
    p_clips.add_argument("--session-id", required=True)

    # delete_session
    p_delete = sub.add_parser("delete_session")
    p_delete.add_argument("--workspace", required=True)
    p_delete.add_argument("--session-id", required=True)

    args = parser.parse_args()

    if args.command == "analyze_session":
        cmd_analyze_session(args.workspace, args.video, args.mic_track, args.desktop_track)
    elif args.command == "refine_session":
        cmd_refine_session(args.workspace, args.session_id)
    elif args.command == "export_clips":
        ids = [s.strip() for s in args.clip_ids.split(",") if s.strip()]
        cmd_export_clips(
            args.workspace, args.session_id, ids,
            mic_track=args.mic_track,
            desktop_track=args.desktop_track,
            mic_volume=args.mic_volume,
            desktop_volume=args.desktop_volume,
            enable_captions=args.enable_captions,
            enable_face_zoom=args.enable_face_zoom,
            auto_detect_player=args.auto_detect_player,
            caption_font_size=args.caption_font_size,
            caption_font_name=args.caption_font_name,
            whisper_model_size=args.whisper_model_size,
        )
    elif args.command == "list_sessions":
        cmd_list_sessions(args.workspace)
    elif args.command == "get_clips":
        cmd_get_clips(args.workspace, args.session_id)
    elif args.command == "delete_session":
        cmd_delete_session(args.workspace, args.session_id)
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
