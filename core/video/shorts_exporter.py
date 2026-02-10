"""
Shorts Exporter — 9:16 vertical video export for reaction shorts.

Layout: Webcam overlay on top of cropped desktop footage.
  - Background: Desktop content cropped to 9:16 (smart crop region or center)
  - Overlay: Creator webcam at top ~35% of frame

Handles non-contiguous segments from LLM-generated shorts.
Uses ffmpeg for all video processing.

Pipeline:
  1. Detect best encoder (GPU → CPU fallback)
  2. For each segment: extract + apply overlay filter
  3. Concatenate all segment chunks
  4. Mix audio from mic + desktop tracks
  5. Mux video + audio → final MP4

Progress is emitted as JSON lines to stdout.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

log = logging.getLogger(__name__)

# Output dimensions (9:16)
OUT_W = 1080
OUT_H = 1920

# Webcam overlay sizing — dynamic based on segment label
WEBCAM_W = OUT_W  # Full width always
WEBCAM_H_ACTIVE = int(OUT_H * 0.38)   # 730px — talking/reacting segments
WEBCAM_H_IDLE = int(OUT_H * 0.22)     # 422px — setup/quiet segments
WEBCAM_H_DEFAULT = int(OUT_H * 0.30)  # 576px — default/full segments


# ---------------------------------------------------------------------------
# Progress
# ---------------------------------------------------------------------------

def _emit_progress(percent: int, stage: str) -> None:
    print(json.dumps({"progress": percent, "stage": stage}), flush=True)


# ---------------------------------------------------------------------------
# Encoder detection (reuse pattern from exporter.py)
# ---------------------------------------------------------------------------

def _detect_encoder() -> Tuple[str, List[str]]:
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
# Webcam region helpers
# ---------------------------------------------------------------------------

def _parse_webcam_region(
    webcam_region: Optional[Dict[str, Any]],
    video_width: int,
    video_height: int,
) -> Optional[Tuple[int, int, int, int]]:
    """Parse webcam region to pixel coords (x, y, w, h). Returns None if no region."""
    if not webcam_region:
        return None

    wx = webcam_region.get("x", 0)
    wy = webcam_region.get("y", 0)
    ww = webcam_region.get("w", 0.25)
    wh = webcam_region.get("h", 0.25)

    # Convert normalized (0-1) to pixels if needed
    if wx <= 1.0 and wy <= 1.0 and ww <= 1.0 and wh <= 1.0:
        crop_x = int(wx * video_width)
        crop_y = int(wy * video_height)
        crop_w = int(ww * video_width)
        crop_h = int(wh * video_height)
    else:
        crop_x = int(wx)
        crop_y = int(wy)
        crop_w = int(ww)
        crop_h = int(wh)

    # Ensure even dimensions
    crop_w = max(2, crop_w - (crop_w % 2))
    crop_h = max(2, crop_h - (crop_h % 2))
    crop_x = max(0, min(crop_x, video_width - crop_w))
    crop_y = max(0, min(crop_y, video_height - crop_h))

    return (crop_x, crop_y, crop_w, crop_h)


# ---------------------------------------------------------------------------
# Desktop content area (excluding webcam region)
# ---------------------------------------------------------------------------

def _compute_desktop_area(
    video_width: int,
    video_height: int,
    webcam_pixels: Optional[Tuple[int, int, int, int]],
    desktop_crop: Optional[Dict[str, Any]] = None,
) -> Tuple[int, int, int, int]:
    """
    Compute the desktop content area by EXCLUDING the webcam region.

    If desktop_crop is provided (pixel or normalized 0-1 coords {x, y, w, h}
    from the user's manual selection), it is used directly.

    If no desktop_crop, excludes the webcam strip and uses the remaining
    full-width desktop area.

    Returns (crop_x, crop_y, crop_w, crop_h) in source pixels.
    """

    # --- If user manually selected a desktop region, use it directly ---
    if desktop_crop:
        cx = desktop_crop.get("x", 0)
        cy = desktop_crop.get("y", 0)
        cw = desktop_crop.get("w", 1.0)
        ch = desktop_crop.get("h", 1.0)
        # Convert normalized → pixels
        if cx <= 1.0 and cy <= 1.0 and cw <= 1.0 and ch <= 1.0:
            dx = int(cx * video_width)
            dy = int(cy * video_height)
            dw = int(cw * video_width)
            dh = int(ch * video_height)
        else:
            dx, dy, dw, dh = int(cx), int(cy), int(cw), int(ch)
        dw = max(2, dw - (dw % 2))
        dh = max(2, dh - (dh % 2))
        dx = max(0, min(dx, video_width - dw))
        dy = max(0, min(dy, video_height - dh))
        return (dx, dy, dw, dh)

    # --- No desktop_crop: compute from webcam region ---
    if not webcam_pixels:
        return (0, 0, video_width, video_height)

    wx, wy, ww, wh = webcam_pixels

    # Check if webcam spans most of the width (full-width strip)
    webcam_is_full_width = ww >= video_width * 0.6

    if webcam_is_full_width:
        webcam_bottom = wy + wh
        space_below = video_height - webcam_bottom
        space_above = wy

        if space_below >= space_above:
            # Webcam at top → desktop is the bottom strip
            dy = webcam_bottom
            dh = video_height - dy
        else:
            # Webcam at bottom → desktop is the top strip
            dy = 0
            dh = wy

        dx = 0
        dw = video_width
    else:
        # Webcam is a small PIP — use the full frame as desktop
        dx = 0
        dy = 0
        dw = video_width
        dh = video_height

    # Ensure even
    dw = max(2, dw - (dw % 2))
    dh = max(2, dh - (dh % 2))
    dx = max(0, dx)
    dy = max(0, dy)

    return (dx, dy, dw, dh)


# ---------------------------------------------------------------------------
# Webcam height per segment label
# ---------------------------------------------------------------------------

def _webcam_height_for_label(label: str) -> int:
    """Pick webcam overlay height based on segment label.

    Talking/reacting segments → bigger webcam.
    Setup/quiet segments → smaller webcam, more desktop visible.
    """
    label = label.lower().strip()
    if label in ("hook", "reaction", "payoff"):
        return WEBCAM_H_ACTIVE
    elif label in ("setup",):
        return WEBCAM_H_IDLE
    else:
        return WEBCAM_H_DEFAULT


# ---------------------------------------------------------------------------
# Overlay filter building
# ---------------------------------------------------------------------------

def _build_overlay_filter(
    video_width: int,
    video_height: int,
    webcam_pixels: Optional[Tuple[int, int, int, int]],
    webcam_h: int = 0,
    desktop_crop: Optional[Dict[str, Any]] = None,
) -> str:
    """
    Build ffmpeg filter_complex for 9:16 stacked layout.

    Layout (top to bottom):
    1. Webcam: cropped from its region → scaled to 1080 x cam_h
    2. Desktop: user-selected region → stretched to 1080 x (1920 - cam_h)

    Output is ALWAYS exactly 1080x1920 for YouTube Shorts.
    Always returns a filter_complex string (never simple -vf).
    """
    cam_h = webcam_h or WEBCAM_H_DEFAULT
    cam_h = cam_h - (cam_h % 2)

    # Compute the desktop content area (excludes webcam + PIP side)
    dx, dy, dw, dh = _compute_desktop_area(video_width, video_height, webcam_pixels, desktop_crop)

    if not webcam_pixels:
        # No webcam — crop desktop area, stretch to exact 9:16
        vf = (
            f"[0:v]crop={dw}:{dh}:{dx}:{dy},"
            f"scale={OUT_W}:{OUT_H}:flags=lanczos,"
            f"setsar=1[out]"
        )
        return vf

    wx, wy, ww, wh = webcam_pixels

    # Desktop fills the area BELOW the webcam, not the full frame.
    desk_h = OUT_H - cam_h
    desk_h = desk_h - (desk_h % 2)  # ensure even

    # filter_complex:
    # 1. Split input into desktop + webcam streams
    # 2. Desktop: crop user-selected region → stretch to 1080 x desk_h
    # 3. Webcam: crop region → scale to fill 1080 x cam_h
    # 4. vstack: webcam on top, desktop below → exact 1080x1920
    vf = (
        f"[0:v]split[desk_src][cam_src];"
        f"[desk_src]crop={dw}:{dh}:{dx}:{dy},"
        f"scale={OUT_W}:{desk_h}:flags=lanczos,setsar=1[desk];"
        f"[cam_src]crop={ww}:{wh}:{wx}:{wy},"
        f"scale={WEBCAM_W}:{cam_h}:force_original_aspect_ratio=increase:flags=lanczos,"
        f"crop={WEBCAM_W}:{cam_h},setsar=1[cam];"
        f"[cam][desk]vstack,scale={OUT_W}:{OUT_H},setsar=1[out]"
    )
    return vf


# ---------------------------------------------------------------------------
# Segment rendering
# ---------------------------------------------------------------------------

def _render_segment(
    video_path: str,
    chunk_path: str,
    start: float,
    end: float,
    vf: str,
    encoder: str,
    encoder_args: List[str],
) -> None:
    """Render a single segment. Always uses filter_complex for guaranteed 9:16."""
    duration = end - start
    if duration <= 0:
        return

    cmd = [
        "ffmpeg", "-y",
        "-ss", str(start),
        "-t", str(duration),
        "-i", video_path,
        "-filter_complex", vf,
        "-map", "[out]",
        "-c:v", encoder, *encoder_args,
        "-an",
        "-pix_fmt", "yuv420p",
        "-aspect", "9:16",
        chunk_path,
    ]
    _run_ffmpeg(cmd, f"render segment {Path(chunk_path).stem}")


# ---------------------------------------------------------------------------
# Audio extraction
# ---------------------------------------------------------------------------

def _extract_audio(
    video_path: str,
    audio_out: str,
    segments: List[Dict[str, Any]],
    mic_track: int = 0,
    desktop_track: int = -1,
    mic_volume: float = 1.0,
    desktop_volume: float = 1.0,
) -> None:
    """Extract and mix audio for the given segments."""
    # Step 1: Extract full mixed audio
    if desktop_track >= 0 and desktop_track != mic_track:
        filter_str = (
            f"[0:a:{mic_track}]volume={mic_volume},aformat=sample_rates=48000:channel_layouts=stereo[mic];"
            f"[0:a:{desktop_track}]volume={desktop_volume},aformat=sample_rates=48000:channel_layouts=stereo[desk];"
            f"[mic][desk]amix=inputs=2:duration=longest[mixed]"
        )
        map_arg = "[mixed]"
    else:
        filter_str = f"[0:a:{mic_track}]volume={mic_volume},aformat=sample_rates=48000:channel_layouts=stereo[mixed]"
        map_arg = "[mixed]"

    full_audio = str(Path(audio_out).parent / "full_audio.aac")
    cmd = [
        "ffmpeg", "-y", "-i", video_path,
        "-filter_complex", filter_str,
        "-map", map_arg,
        "-c:a", "aac", "-b:a", "192k",
        full_audio,
    ]
    _run_ffmpeg(cmd, "audio extract")

    # Step 2: Trim and concat segments
    if len(segments) == 1:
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

    try:
        os.remove(full_audio)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Concat + Mux
# ---------------------------------------------------------------------------

def _concat_chunks(chunk_paths: List[str], output_path: str, temp_dir: Path) -> None:
    list_file = temp_dir / "concat_list.txt"
    with open(list_file, "w") as f:
        for cp in chunk_paths:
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


def _mux_final(video_path: str, audio_path: str, output_path: str) -> None:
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
    log.info("FFmpeg [%s]: %s", label, " ".join(cmd))
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
    if result.returncode != 0:
        stderr_tail = result.stderr[-500:] if result.stderr else "(no stderr)"
        raise RuntimeError(f"FFmpeg failed ({label}): {stderr_tail}")


# ---------------------------------------------------------------------------
# Main export function
# ---------------------------------------------------------------------------

def export_short(
    video_path: str,
    output_path: str,
    segments: List[Dict[str, Any]],
    webcam_region: Optional[Dict[str, Any]] = None,
    desktop_crop: Optional[Dict[str, Any]] = None,
    mic_track: int = 0,
    desktop_track: int = -1,
    mic_volume: float = 1.0,
    desktop_volume: float = 1.0,
    video_width: int = 1920,
    video_height: int = 1080,
    title: str = "",
) -> Dict[str, Any]:
    """
    Export a single short as a 9:16 video with webcam overlay on desktop.

    Args:
        video_path: Source video path
        output_path: Where to write the final MP4
        segments: List of {start, end, label} dicts (may be non-contiguous)
        webcam_region: {x, y, w, h} for webcam crop (None = no overlay)
        desktop_crop: {x, y, w, h} for desktop focus area (None = center crop)
        mic_track: Audio track index for creator mic
        desktop_track: Audio track index for desktop audio
        mic_volume: Volume multiplier for mic
        desktop_volume: Volume multiplier for desktop
        video_width: Source video width
        video_height: Source video height
        title: Short title (for logging)

    Returns:
        {success: bool, output: str, duration: float, ...}
    """
    try:
        return _do_export(
            video_path, output_path, segments, webcam_region, desktop_crop,
            mic_track, desktop_track, mic_volume, desktop_volume,
            video_width, video_height, title,
        )
    except Exception as e:
        log.error("Short export failed: %s", e, exc_info=True)
        return {"success": False, "error": str(e)}


def _do_export(
    video_path: str,
    output_path: str,
    segments: List[Dict[str, Any]],
    webcam_region: Optional[Dict[str, Any]],
    desktop_crop: Optional[Dict[str, Any]],
    mic_track: int,
    desktop_track: int,
    mic_volume: float,
    desktop_volume: float,
    video_width: int,
    video_height: int,
    title: str,
) -> Dict[str, Any]:

    if not segments:
        return {"success": False, "error": "No segments to export"}

    total_duration = sum(s["end"] - s["start"] for s in segments)
    log.info("Exporting short: '%s' (%.1fs, %d segments)", title or "Untitled", total_duration, len(segments))

    temp_dir = Path(output_path).parent / "_lre_short_temp"
    if temp_dir.exists():
        shutil.rmtree(temp_dir)
    temp_dir.mkdir(parents=True)

    try:
        # --- Step 1: Detect encoder ---
        _emit_progress(0, "Detecting encoder...")
        encoder, encoder_args = _detect_encoder()

        # --- Step 2: Parse webcam region & compute desktop area ---
        _emit_progress(3, "Building overlay layout...")
        webcam_pixels = _parse_webcam_region(webcam_region, video_width, video_height)
        has_webcam = webcam_pixels is not None

        desk_area = _compute_desktop_area(video_width, video_height, webcam_pixels)
        log.info("Layout: %s | Source: %dx%d", "webcam_overlay" if has_webcam else "desktop_only", video_width, video_height)
        if has_webcam:
            log.info("  Webcam region: x=%d y=%d w=%d h=%d", *webcam_pixels)
        log.info("  Desktop area:  x=%d y=%d w=%d h=%d → stretch to %dx%d",
                 *desk_area, OUT_W, OUT_H)

        # --- Step 3: Render video segments (per-segment webcam height) ---
        chunk_paths: List[str] = []
        total_segs = len(segments)

        for i, seg in enumerate(segments):
            pct = 5 + int((i / total_segs) * 70)
            label = seg.get("label", "")
            _emit_progress(pct, f"Rendering segment {i + 1}/{total_segs} ({label})")

            # Dynamic webcam height based on segment label
            cam_h = _webcam_height_for_label(label)
            # Per-segment desktop_crop from vision LLM, fallback to top-level
            seg_desk_crop = seg.get("desktop_crop") or desktop_crop
            seg_vf = _build_overlay_filter(
                video_width, video_height, webcam_pixels,
                webcam_h=cam_h, desktop_crop=seg_desk_crop,
            )
            log.info("  Seg %d [%s]: webcam_h=%d, desk_crop=%s",
                     i, label, cam_h, seg_desk_crop or "heuristic")
            log.info("  Filter: %s", seg_vf[:200])

            chunk_path = str(temp_dir / f"seg_{i:03d}.mp4")
            _render_segment(
                video_path, chunk_path,
                seg["start"], seg["end"],
                seg_vf, encoder, encoder_args,
            )
            chunk_paths.append(chunk_path)

            # Verify output dimensions on first segment
            if i == 0:
                try:
                    probe = subprocess.run(
                        ["ffprobe", "-v", "error", "-select_streams", "v:0",
                         "-show_entries", "stream=width,height",
                         "-of", "csv=p=0", chunk_path],
                        capture_output=True, text=True, timeout=10,
                    )
                    log.info("  First chunk dimensions: %s", probe.stdout.strip())
                except Exception as e:
                    log.warning("  Could not probe chunk: %s", e)

        # --- Step 4: Concatenate segments ---
        _emit_progress(78, "Concatenating segments...")
        if len(chunk_paths) == 1:
            concat_path = chunk_paths[0]
        else:
            concat_path = str(temp_dir / "concat.mp4")
            _concat_chunks(chunk_paths, concat_path, temp_dir)

        # --- Step 5: Extract & mix audio ---
        _emit_progress(85, "Mixing audio...")
        audio_path = str(temp_dir / "audio.aac")
        _extract_audio(
            video_path, audio_path, segments,
            mic_track, desktop_track,
            mic_volume, desktop_volume,
        )

        # --- Step 6: Final mux ---
        _emit_progress(93, "Finalizing...")
        _mux_final(concat_path, audio_path, output_path)

        _emit_progress(100, "Complete")

        return {
            "success": True,
            "output": output_path,
            "duration": round(total_duration, 1),
            "segments": len(segments),
            "encoder_used": encoder,
            "layout": "webcam_overlay" if has_webcam else "desktop_stretch",
        }

    finally:
        try:
            shutil.rmtree(temp_dir)
        except Exception:
            pass
