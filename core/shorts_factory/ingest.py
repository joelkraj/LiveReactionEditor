"""
Session ingestion for Shorts Factory.

Loads a scrolling session recording and extracts metadata:
  - Video duration and resolution
  - Region info (webcam left half, desktop right half)
  - Audio track count
  - Associated marker file (if exists)
"""

import json
import logging
import os
import subprocess
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

log = logging.getLogger(__name__)

# Side-by-side layout constants (3840x1080 canvas)
FULL_W = 3840
FULL_H = 1080
HALF_W = 1920
HALF_H = 1080

# Webcam = left half, Desktop = right half
WEBCAM_REGION = {"x": 0, "y": 0, "w": HALF_W, "h": HALF_H}  # Left half
DESKTOP_REGION = {"x": HALF_W, "y": 0, "w": HALF_W, "h": HALF_H}  # Right half


def probe_video(video_path: str) -> Optional[Dict[str, Any]]:
    """
    Probe a video file with ffprobe and return metadata.

    Returns dict with: duration, width, height, fps, audio_tracks, codec.
    """
    if not os.path.isfile(video_path):
        log.error("Video file not found: %s", video_path)
        return None

    cmd = [
        "ffprobe", "-v", "quiet",
        "-print_format", "json",
        "-show_format", "-show_streams",
        video_path,
    ]

    try:
        result = subprocess.run(cmd, capture_output=True, timeout=30)
        if result.returncode != 0:
            log.error("ffprobe failed: %s", result.stderr.decode()[:500])
            return None

        data = json.loads(result.stdout)
    except Exception as e:
        log.error("Failed to probe video: %s", e)
        return None

    # Extract video stream info
    video_stream = None
    audio_tracks = 0
    for stream in data.get("streams", []):
        if stream.get("codec_type") == "video" and video_stream is None:
            video_stream = stream
        elif stream.get("codec_type") == "audio":
            audio_tracks += 1

    if video_stream is None:
        log.error("No video stream found in %s", video_path)
        return None

    # Parse FPS
    fps = 30.0
    r_frame_rate = video_stream.get("r_frame_rate", "30/1")
    try:
        num, den = r_frame_rate.split("/")
        fps = round(int(num) / int(den), 2)
    except (ValueError, ZeroDivisionError):
        pass

    duration = float(data.get("format", {}).get("duration", 0))

    info = {
        "path": video_path,
        "duration": duration,
        "width": int(video_stream.get("width", 0)),
        "height": int(video_stream.get("height", 0)),
        "fps": fps,
        "audio_tracks": audio_tracks,
        "codec": video_stream.get("codec_name", "unknown"),
        "file_size_mb": round(os.path.getsize(video_path) / (1024 * 1024), 1),
    }

    log.info("Probed %s: %dx%d @ %.1ffps, %.1fs, %d audio tracks, %.1f MB",
             os.path.basename(video_path),
             info["width"], info["height"], info["fps"],
             info["duration"], info["audio_tracks"], info["file_size_mb"])

    return info


def find_marker_file(video_path: str) -> Optional[str]:
    """
    Find the associated marker file for a video.

    Search order:
      1. video_name_markers.json (exact match, same directory)
      2. video_name.markers.json (exact match, same directory)
      3. Any *_markers.json in same directory (most recent first)
    """
    base = Path(video_path)
    stem = base.stem
    video_dir = base.parent

    # 1. Exact name match
    exact_candidates = [
        video_dir / f"{stem}_markers.json",
        video_dir / f"{stem}.markers.json",
    ]
    for candidate in exact_candidates:
        if candidate.is_file():
            log.info("Found exact marker file: %s", candidate)
            return str(candidate)

    # 2. Any *_markers.json in the same directory (pick most recent)
    marker_files = sorted(
        video_dir.glob("*_markers.json"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if marker_files:
        log.info("Found marker file (directory scan): %s", marker_files[0])
        return str(marker_files[0])

    log.info("No marker file found for %s", video_path)
    return None


def validate_session_input(video_path: str) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    """
    Validate a video file is suitable for Shorts Factory processing.

    Returns (is_valid, message, probe_info).
    """
    info = probe_video(video_path)
    if info is None:
        return False, "Failed to probe video file", None

    # Check for at least 2 audio tracks (mic + desktop)
    if info["audio_tracks"] < 2:
        return (
            False,
            f"Video has {info['audio_tracks']} audio track(s), need at least 2 (mic + desktop)",
            info,
        )

    # Check duration is reasonable (at least 30s)
    if info["duration"] < 30:
        return False, f"Video is only {info['duration']:.0f}s — too short for a session", info

    # Warn (but don't fail) if not expected resolution
    if info["width"] < 3840:
        log.warning("Video is %dx%d — expected 3840x1080 for side-by-side layout. "
                     "Webcam/desktop regions may need adjustment.", info["width"], info["height"])

    return True, "OK", info
