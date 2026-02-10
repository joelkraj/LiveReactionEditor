"""
Exporter — reliable video export engine.

Strategy:
  1. Render each kept segment as one file with audio + video:
     - Single input: the original video file (audio + video share timestamps)
     - Zoom sub-chunks handled internally via split+trim+crop+concat
       inside a single filter_complex per segment
     - Audio mixed/trimmed from the same input with crossfade at cut boundaries
  2. Concat all segment files (A+V) with concat demuxer
  3. Output final MP4 with +faststart

Audio and video stay in sync because they come from the same source file.
Progress is printed as JSON lines to stdout.
"""

from __future__ import annotations

import json
import logging
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Progress helper
# ---------------------------------------------------------------------------

def _emit_progress(percent: int, stage: str) -> None:
    """Print a progress JSON line to stdout (for Rust to capture)."""
    print(json.dumps({"progress": percent, "stage": stage}), flush=True)


# ---------------------------------------------------------------------------
# Encoder detection
# ---------------------------------------------------------------------------

def _detect_encoder() -> Tuple[str, List[str]]:
    """
    Auto-detect best available encoder.
    Priority: NVENC > QSV > AMF > CPU (libx264).
    Returns (encoder_name, extra_args).
    """
    candidates = [
        ("h264_nvenc", ["-preset", "p4", "-cq", "23", "-b:v", "0"]),
        ("h264_qsv", ["-preset", "medium", "-global_quality", "23"]),
        ("h264_amf", ["-quality", "balanced", "-rc", "cqp", "-qp_i", "23", "-qp_p", "23"]),
    ]

    for enc, args in candidates:
        try:
            result = subprocess.run(
                ["ffmpeg", "-hide_banner", "-f", "lavfi", "-i", "nullsrc=s=64x64:d=0.1",
                 "-c:v", enc, "-f", "null", "-"],
                capture_output=True, timeout=10,
            )
            if result.returncode == 0:
                log.info("Using GPU encoder: %s", enc)
                return (enc, args)
        except Exception:
            continue

    log.info("Using CPU encoder: libx264")
    return ("libx264", ["-preset", "fast", "-crf", "23"])


# ---------------------------------------------------------------------------
# Crop math
# ---------------------------------------------------------------------------

def _compute_crop(
    scale: float,
    center_x: float,
    center_y: float,
    video_width: int,
    video_height: int,
) -> Tuple[int, int, int, int]:
    """
    Compute crop rectangle for a given zoom scale and center.
    Returns (crop_w, crop_h, crop_x, crop_y) — all even.
    """
    if scale <= 1.0:
        return (video_width, video_height, 0, 0)

    crop_w = int(video_width / scale)
    crop_h = int(video_height / scale)

    # Make even
    crop_w = crop_w - (crop_w % 2)
    crop_h = crop_h - (crop_h % 2)

    # Center
    cx = int(center_x * video_width)
    cy = int(center_y * video_height)

    crop_x = cx - crop_w // 2
    crop_y = cy - crop_h // 2

    # Clamp to bounds
    crop_x = max(0, min(crop_x, video_width - crop_w))
    crop_y = max(0, min(crop_y, video_height - crop_h))

    return (crop_w, crop_h, crop_x, crop_y)


# ---------------------------------------------------------------------------
# Build render plan
# ---------------------------------------------------------------------------

def _intersect_zoom_windows(
    seg_start: float,
    seg_end: float,
    zoom_windows: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """
    Intersect a segment with zoom_windows to produce sub-segments,
    each with exactly one scale/center.
    Gaps (no zoom window) get scale=1.0.
    """
    # Filter relevant windows
    relevant = []
    for zw in zoom_windows:
        if zw["end"] <= seg_start or zw["start"] >= seg_end:
            continue
        relevant.append({
            "start": max(zw["start"], seg_start),
            "end": min(zw["end"], seg_end),
            "scale": zw["scale"],
            "center_x": zw.get("center_x", 0.5),
            "center_y": zw.get("center_y", 0.5),
        })

    if not relevant:
        return [{
            "start": seg_start, "end": seg_end,
            "scale": 1.0, "center_x": 0.5, "center_y": 0.5,
        }]

    # Sort by start
    relevant.sort(key=lambda x: x["start"])

    # Fill gaps
    result: List[Dict[str, Any]] = []
    cursor = seg_start
    for zw in relevant:
        if zw["start"] > cursor + 0.01:
            result.append({
                "start": cursor, "end": zw["start"],
                "scale": 1.0, "center_x": 0.5, "center_y": 0.5,
            })
        result.append(zw)
        cursor = zw["end"]

    if cursor < seg_end - 0.01:
        result.append({
            "start": cursor, "end": seg_end,
            "scale": 1.0, "center_x": 0.5, "center_y": 0.5,
        })

    return result


# ---------------------------------------------------------------------------
# Main export
# ---------------------------------------------------------------------------

def export(
    video_path: str,
    output_path: str,
    segments: List[Dict[str, Any]],
    zoom_windows: List[Dict[str, Any]],
    webcam_regions: Optional[List[Dict[str, Any]]] = None,
    mic_track: int = 0,
    desktop_track: int = -1,
    video_width: int = 1920,
    video_height: int = 1080,
) -> Dict[str, Any]:
    """
    Export edited video.

    Returns dict with success/error status.
    Progress is emitted as JSON lines to stdout during execution.
    """
    try:
        return _do_export(
            video_path, output_path, segments, zoom_windows,
            webcam_regions or [], mic_track, desktop_track,
            video_width, video_height,
        )
    except Exception as e:
        log.error("Export failed: %s", e, exc_info=True)
        return {"success": False, "error": str(e)}


def _do_export(
    video_path: str,
    output_path: str,
    segments: List[Dict[str, Any]],
    zoom_windows: List[Dict[str, Any]],
    webcam_regions: List[Dict[str, Any]],
    mic_track: int,
    desktop_track: int,
    video_width: int,
    video_height: int,
) -> Dict[str, Any]:

    temp_dir = Path(output_path).parent / "_lre_export_temp"
    if temp_dir.exists():
        shutil.rmtree(temp_dir)
    temp_dir.mkdir(parents=True)

    try:
        # Detect encoder
        _emit_progress(0, "Detecting encoder...")
        encoder, encoder_args = _detect_encoder()

        # --- Step 1: Render each segment (video + audio from same source) ---
        _emit_progress(2, "Preparing...")
        total_segments = len(segments)
        if total_segments == 0:
            return {"success": False, "error": "No segments to export"}

        segment_paths: List[str] = []
        for i, seg in enumerate(segments):
            pct = 5 + int((i / total_segments) * 85)
            _emit_progress(pct, f"Rendering segment {i + 1}/{total_segments}")

            # Get zoom sub-chunks for this segment
            ctx = seg.get("context", "desktop")
            if ctx == "desktop":
                sub_chunks = [{
                    "start": seg["start"], "end": seg["end"],
                    "scale": 1.0, "center_x": 0.5, "center_y": 0.5,
                }]
            else:
                sub_chunks = _intersect_zoom_windows(
                    seg["start"], seg["end"], zoom_windows,
                )

            seg_path = str(temp_dir / f"seg_{i:05d}.mp4")
            _render_segment(
                video_path, seg_path, seg,
                sub_chunks, video_width, video_height,
                mic_track, desktop_track,
                encoder, encoder_args,
                is_first=(i == 0),
                is_last=(i == total_segments - 1),
            )
            segment_paths.append(seg_path)

        # --- Step 2: Concatenate segments ---
        _emit_progress(92, "Concatenating...")
        if len(segment_paths) == 1:
            # Single segment — just copy + faststart
            _add_faststart(segment_paths[0], output_path)
        else:
            _concat_segments(segment_paths, output_path, temp_dir)

        _emit_progress(100, "Complete")
        return {
            "success": True,
            "output": output_path,
            "encoder_used": encoder,
        }

    finally:
        # Cleanup temp
        try:
            shutil.rmtree(temp_dir)
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Segment rendering (video + audio from same source)
# ---------------------------------------------------------------------------

_FADE_MS = 0.05  # 50ms crossfade at cut boundaries


def _crop_scale_vf(
    sc: Dict[str, Any],
    video_width: int,
    video_height: int,
) -> str:
    """Build crop+scale filter string for a zoom sub-chunk."""
    scale = sc.get("scale", 1.0)
    if scale > 1.01:
        crop_w, crop_h, crop_x, crop_y = _compute_crop(
            scale, sc.get("center_x", 0.5), sc.get("center_y", 0.5),
            video_width, video_height,
        )
        return (
            f"crop={crop_w}:{crop_h}:{crop_x}:{crop_y},"
            f"scale={video_width}:{video_height}:flags=lanczos,setsar=1"
        )
    return f"scale={video_width}:{video_height}:flags=lanczos,setsar=1"


def _render_segment(
    video_path: str,
    segment_path: str,
    segment: Dict[str, Any],
    zoom_sub_chunks: List[Dict[str, Any]],
    video_width: int,
    video_height: int,
    mic_track: int,
    desktop_track: int,
    encoder: str,
    encoder_args: List[str],
    is_first: bool,
    is_last: bool,
) -> None:
    """
    Render one segment with all zoom transitions + audio in a single ffmpeg call.

    Uses -ss (input seeking) + -t (output duration) so both A/V are seeked
    together from the same file.  setpts=PTS-STARTPTS normalises any residual
    timestamp offset to 0.  No trim/atrim needed for single-zoom; multi-zoom
    uses relative trim after normalisation.
    """
    seg_start = segment["start"]
    seg_end = segment["end"]
    seg_dur = seg_end - seg_start

    if seg_dur <= 0:
        return

    n = len(zoom_sub_chunks)

    # --- Video filter chain ---
    # After -ss, timestamps may or may not be rebased; setpts normalises to 0.
    if n <= 1:
        # Single zoom level — no trim needed (-ss/-t handle timing)
        sc = zoom_sub_chunks[0] if zoom_sub_chunks else {
            "scale": 1.0, "center_x": 0.5, "center_y": 0.5,
        }
        crop_scale = _crop_scale_vf(sc, video_width, video_height)
        video_filter = f"[0:v]setpts=PTS-STARTPTS,{crop_scale}[vout]"
    else:
        # Multiple zoom sub-chunks: normalise → split → relative-trim → concat
        parts: List[str] = []
        split_labels = "".join(f"[v{i}]" for i in range(n))
        parts.append(
            f"[0:v]setpts=PTS-STARTPTS,split={n}{split_labels}"
        )

        for i, sc in enumerate(zoom_sub_chunks):
            rel_start = max(0.0, sc["start"] - seg_start)
            rel_end = min(seg_dur, sc["end"] - seg_start)
            crop_scale = _crop_scale_vf(sc, video_width, video_height)
            parts.append(
                f"[v{i}]trim=start={rel_start:.6f}:end={rel_end:.6f},"
                f"setpts=PTS-STARTPTS,{crop_scale}[s{i}]"
            )

        concat_in = "".join(f"[s{i}]" for i in range(n))
        parts.append(f"{concat_in}concat=n={n}:v=1:a=0[vout]")
        video_filter = ";".join(parts)

    # --- Audio filter chain ---
    # -ss seeks both A/V together; -t limits output duration.
    # No atrim needed — just normalise timestamps and optionally mix+fade.
    if desktop_track >= 0 and desktop_track != mic_track:
        audio_filter = (
            f"[0:a:{mic_track}]aformat=sample_rates=48000:channel_layouts=stereo[mic];"
            f"[0:a:{desktop_track}]aformat=sample_rates=48000:channel_layouts=stereo[desk];"
            f"[mic][desk]amix=inputs=2:duration=longest,asetpts=PTS-STARTPTS"
        )
    else:
        audio_filter = f"[0:a:{mic_track}]asetpts=PTS-STARTPTS"

    if not is_first:
        audio_filter += f",afade=t=in:st=0:d={_FADE_MS}"
    if not is_last:
        fade_out_start = max(0, seg_dur - _FADE_MS)
        audio_filter += f",afade=t=out:st={fade_out_start:.6f}:d={_FADE_MS}"
    audio_filter += "[aout]"

    filter_complex = video_filter + ";" + audio_filter

    cmd = [
        "ffmpeg", "-y",
        "-ss", f"{seg_start:.6f}",
        "-i", video_path,
        "-t", f"{seg_dur:.6f}",
        "-filter_complex", filter_complex,
        "-map", "[vout]", "-map", "[aout]",
        "-c:v", encoder, *encoder_args,
        "-c:a", "aac", "-b:a", "192k",
        "-pix_fmt", "yuv420p",
        segment_path,
    ]
    log.info("Segment %s: start=%.4f dur=%.4f filter=%s",
             Path(segment_path).stem, seg_start, seg_dur, filter_complex)
    _run_ffmpeg(cmd, f"render segment {Path(segment_path).stem}")


# ---------------------------------------------------------------------------
# Concatenation
# ---------------------------------------------------------------------------

def _concat_segments(
    segment_paths: List[str],
    output_path: str,
    temp_dir: Path,
) -> None:
    """Concatenate segment files (each has A+V) into final output."""
    list_file = temp_dir / "concat_list.txt"
    with open(list_file, "w") as f:
        for sp in segment_paths:
            abs_path = str(Path(sp).resolve()).replace("\\", "/").replace("'", "'\\''")
            f.write(f"file '{abs_path}'\n")

    cmd = [
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0",
        "-i", str(list_file),
        "-c", "copy",
        "-movflags", "+faststart",
        output_path,
    ]
    _run_ffmpeg(cmd, "concat segments")


def _add_faststart(input_path: str, output_path: str) -> None:
    """Re-mux a single file to add faststart flag."""
    cmd = [
        "ffmpeg", "-y",
        "-i", input_path,
        "-c", "copy",
        "-movflags", "+faststart",
        output_path,
    ]
    _run_ffmpeg(cmd, "faststart")


# ---------------------------------------------------------------------------
# FFmpeg runner
# ---------------------------------------------------------------------------

def _run_ffmpeg(cmd: List[str], label: str) -> None:
    """Run an ffmpeg command, raising on failure."""
    log.debug("FFmpeg [%s]: %s", label, " ".join(cmd))
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
    if result.returncode != 0:
        stderr_tail = result.stderr[-2000:] if result.stderr else "(no stderr)"
        cmd_str = " ".join(cmd)
        raise RuntimeError(
            f"FFmpeg failed ({label}): {stderr_tail}\n\nCommand: {cmd_str}"
        )
