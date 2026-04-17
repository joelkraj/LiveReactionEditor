"""
Exporter — reliable video export engine.

Strategy:
  1. Premix audio (mic + desktop) into a single AAC file
  2. Render each kept segment as a video chunk:
     - Desktop segments: encode with no crop filter (just scale to target)
     - Webcam segments: split by zoom_windows, each sub-chunk gets crop+scale
  3. Concat all chunks with concat demuxer
  4. Mux premixed audio onto concatenated video
  5. Output final MP4 with +faststart

All chunks are encoded with identical settings to avoid concat failures.
Progress is printed as JSON lines to stdout.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import sys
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


def _build_render_plan(
    segments: List[Dict[str, Any]],
    zoom_windows: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """
    Build a flat list of render chunks from segments + zoom_windows.
    Each chunk: {start, end, scale, center_x, center_y, context}
    """
    chunks: List[Dict[str, Any]] = []

    for seg in segments:
        ctx = seg.get("context", "desktop")
        if ctx == "desktop":
            # No zoom for desktop
            chunks.append({
                "start": seg["start"],
                "end": seg["end"],
                "scale": 1.0,
                "center_x": 0.5,
                "center_y": 0.5,
                "context": "desktop",
            })
        else:
            # Webcam: intersect with zoom windows
            sub_chunks = _intersect_zoom_windows(seg["start"], seg["end"], zoom_windows)
            for sc in sub_chunks:
                sc["context"] = "webcam"
                chunks.append(sc)

    # Merge adjacent chunks with same scale/center to avoid excessive FFmpeg calls
    if len(chunks) <= 1:
        return chunks
    merged: List[Dict[str, Any]] = [chunks[0]]
    for c in chunks[1:]:
        prev = merged[-1]
        same_scale = abs(prev.get("scale", 1.0) - c.get("scale", 1.0)) < 0.001
        same_center = (abs(prev.get("center_x", 0.5) - c.get("center_x", 0.5)) < 0.001 and
                       abs(prev.get("center_y", 0.5) - c.get("center_y", 0.5)) < 0.001)
        contiguous = abs(prev["end"] - c["start"]) < 0.05
        same_ctx = prev.get("context") == c.get("context")
        if same_scale and same_center and contiguous and same_ctx:
            prev["end"] = c["end"]
        else:
            merged.append(c)
    return merged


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

        # --- Step 1: Premix audio ---
        _emit_progress(2, "Mixing audio...")
        audio_path = temp_dir / "audio.aac"
        _premix_audio(video_path, str(audio_path), mic_track, desktop_track, segments)

        # --- Step 2: Build render plan ---
        log.info("Export received %d segments, %d zoom_windows", len(segments), len(zoom_windows))
        for i, seg in enumerate(segments):
            log.info("  Segment %d: %.3f-%.3f context=%s", i, seg["start"], seg["end"], seg.get("context", "MISSING"))
        for i, zw in enumerate(zoom_windows[:5]):
            log.info("  ZoomWindow %d: %.3f-%.3f scale=%.3f", i, zw["start"], zw["end"], zw["scale"])
        if len(zoom_windows) > 5:
            log.info("  ... and %d more zoom windows", len(zoom_windows) - 5)

        render_plan = _build_render_plan(segments, zoom_windows)
        total_chunks = len(render_plan)
        zoomed_chunks = sum(1 for c in render_plan if c.get("scale", 1.0) > 1.01)
        log.info("Render plan: %d total chunks, %d with zoom applied", total_chunks, zoomed_chunks)
        if total_chunks == 0:
            return {"success": False, "error": "No segments to export"}

        # --- Step 3: Render video chunks ---
        chunk_paths: List[str] = []
        for i, chunk in enumerate(render_plan):
            pct = 5 + int((i / total_chunks) * 80)
            _emit_progress(pct, f"Rendering chunk {i + 1}/{total_chunks}")

            chunk_path = str(temp_dir / f"chunk_{i:05d}.mp4")
            _render_chunk(
                video_path, chunk_path, chunk,
                video_width, video_height,
                encoder, encoder_args,
            )
            chunk_paths.append(chunk_path)

        # --- Step 4: Concatenate ---
        _emit_progress(88, "Concatenating video...")
        concat_video_path = str(temp_dir / "concat.mp4")
        _concat_chunks(chunk_paths, concat_video_path, temp_dir)

        # --- Step 5: Mux audio ---
        _emit_progress(94, "Muxing audio...")
        _mux_final(concat_video_path, str(audio_path), output_path)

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
# Audio premix
# ---------------------------------------------------------------------------

def _premix_audio(
    video_path: str,
    audio_out: str,
    mic_track: int,
    desktop_track: int,
    segments: List[Dict[str, Any]],
) -> None:
    """
    Extract and mix audio tracks, trimmed to match kept segments.
    Produces a single AAC file.
    """
    # Build a complex filter to select and concat segment ranges
    # For simplicity and reliability, we extract full audio then trim+concat
    # using the segment list.

    # Step 1: Extract full mixed audio
    filter_parts = []
    inputs = []

    if desktop_track >= 0 and desktop_track != mic_track:
        # Mix mic + desktop
        inputs = ["-i", video_path]
        filter_parts = [
            f"[0:a:{mic_track}]aformat=sample_rates=48000:channel_layouts=stereo[mic];",
            f"[0:a:{desktop_track}]aformat=sample_rates=48000:channel_layouts=stereo[desk];",
            "[mic][desk]amix=inputs=2:duration=longest[mixed]",
        ]
        filter_str = "".join(filter_parts)
        map_arg = "[mixed]"
    else:
        # Single track
        inputs = ["-i", video_path]
        filter_str = f"[0:a:{mic_track}]aformat=sample_rates=48000:channel_layouts=stereo[mixed]"
        map_arg = "[mixed]"

    # Extract full mixed audio first
    full_audio = str(Path(audio_out).parent / "full_audio.aac")
    cmd = [
        "ffmpeg", "-y", *inputs,
        "-filter_complex", filter_str,
        "-map", map_arg,
        "-c:a", "aac", "-b:a", "192k",
        full_audio,
    ]
    _run_ffmpeg(cmd, "audio premix")

    # Now trim and concat segments from the full audio
    # Build concat filter for audio segments
    if len(segments) == 1:
        # Simple case: single segment
        seg = segments[0]
        cmd = [
            "ffmpeg", "-y",
            "-ss", str(seg["start"]), "-t", str(seg["end"] - seg["start"]),
            "-i", full_audio,
            "-c:a", "aac", "-b:a", "192k",
            audio_out,
        ]
        _run_ffmpeg(cmd, "audio trim")
    else:
        # Multi-segment: use concat filter
        filter_parts = []
        for i, seg in enumerate(segments):
            filter_parts.append(
                f"[0]atrim=start={seg['start']}:end={seg['end']},asetpts=PTS-STARTPTS[a{i}];"
            )
        concat_inputs = "".join(f"[a{i}]" for i in range(len(segments)))
        filter_parts.append(f"{concat_inputs}concat=n={len(segments)}:v=0:a=1[outa]")
        filter_str = "".join(filter_parts)

        cmd = [
            "ffmpeg", "-y",
            "-i", full_audio,
            "-filter_complex", filter_str,
            "-map", "[outa]",
            "-c:a", "aac", "-b:a", "192k",
            audio_out,
        ]
        _run_ffmpeg(cmd, "audio segment concat")

    # Clean up full audio
    try:
        os.remove(full_audio)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Chunk rendering
# ---------------------------------------------------------------------------

def _render_chunk(
    video_path: str,
    chunk_path: str,
    chunk: Dict[str, Any],
    video_width: int,
    video_height: int,
    encoder: str,
    encoder_args: List[str],
) -> None:
    """Render a single video chunk (no audio)."""
    start = chunk["start"]
    duration = chunk["end"] - chunk["start"]
    scale = chunk.get("scale", 1.0)
    cx = chunk.get("center_x", 0.5)
    cy = chunk.get("center_y", 0.5)

    if duration <= 0:
        return

    # Build video filter
    if scale > 1.01:
        crop_w, crop_h, crop_x, crop_y = _compute_crop(
            scale, cx, cy, video_width, video_height,
        )
        vf = f"crop={crop_w}:{crop_h}:{crop_x}:{crop_y},scale={video_width}:{video_height}:flags=lanczos"
    else:
        # No zoom — just ensure consistent output size
        vf = f"scale={video_width}:{video_height}:flags=lanczos"

    cmd = [
        "ffmpeg", "-y",
        "-ss", str(start),
        "-t", str(duration),
        "-i", video_path,
        "-vf", vf,
        "-c:v", encoder, *encoder_args,
        "-an",  # no audio in chunks
        "-pix_fmt", "yuv420p",
        chunk_path,
    ]
    _run_ffmpeg(cmd, f"render chunk {Path(chunk_path).stem}")


# ---------------------------------------------------------------------------
# Concatenation
# ---------------------------------------------------------------------------

def _concat_chunks(
    chunk_paths: List[str],
    output_path: str,
    temp_dir: Path,
) -> None:
    """Concatenate video chunks using concat demuxer."""
    list_file = temp_dir / "concat_list.txt"
    with open(list_file, "w") as f:
        for cp in chunk_paths:
            # Use absolute paths with proper escaping
            abs_path = str(Path(cp).resolve()).replace("\\", "/").replace("'", "'\\''")
            f.write(f"file '{abs_path}'\n")

    cmd = [
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0",
        "-i", str(list_file),
        "-c", "copy",
        output_path,
    ]
    _run_ffmpeg(cmd, "concat")


# ---------------------------------------------------------------------------
# Final mux
# ---------------------------------------------------------------------------

def _mux_final(
    video_path: str,
    audio_path: str,
    output_path: str,
) -> None:
    """Mux video + audio into final MP4 with faststart."""
    cmd = [
        "ffmpeg", "-y",
        "-i", video_path,
        "-i", audio_path,
        "-c:v", "copy",
        "-c:a", "copy",
        "-movflags", "+faststart",
        "-shortest",
        output_path,
    ]
    _run_ffmpeg(cmd, "final mux")


# ---------------------------------------------------------------------------
# FFmpeg runner
# ---------------------------------------------------------------------------

def _run_ffmpeg(cmd: List[str], label: str) -> None:
    """Run an ffmpeg command, raising on failure."""
    log.debug("FFmpeg [%s]: %s", label, " ".join(cmd))
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
    if result.returncode != 0:
        stderr_tail = result.stderr[-500:] if result.stderr else "(no stderr)"
        raise RuntimeError(f"FFmpeg failed ({label}): {stderr_tail}")
