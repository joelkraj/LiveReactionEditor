"""
9:16 Compositor for Shorts Factory.

Exports individual clips as vertical reaction shorts:
  - Desktop content (pure video extraction) on top ~73%
  - Webcam (face-centered crop) on bottom ~27%
  - Mixed audio from mic + desktop tracks

Source layout: 3840x1080 canvas, webcam left 1920x1080, desktop right 1920x1080.

Desktop crop strategy (per platform):
  - yt / tiktok  : fixed standard crop (x=780, w=503, top=152, h=896)
                   measured from source recordings — excludes browser chrome,
                   YT search bar, left sidebar, and like/comment panel.
  - reddit / twitter : center-column crop (fixed margin)
  - generic / ""  : full desktop half, scale to fill

Uses FFmpeg for all processing. GPU encoder with CPU fallback.
Progress emitted as JSON lines to stdout.
"""

from __future__ import annotations

import json
import logging
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Output geometry
# ---------------------------------------------------------------------------
OUT_W = 1080
OUT_H = 1920

DESKTOP_H = 1270   # top portion — desktop content
WEBCAM_H  = OUT_H - DESKTOP_H   # 650 px — bottom portion

# ---------------------------------------------------------------------------
# Source canvas (3840 x 1080)
# ---------------------------------------------------------------------------
SRC_WEBCAM_X = 0
SRC_WEBCAM_W = 1920
SRC_DESKTOP_X = 1920
SRC_DESKTOP_W = 1920
SRC_H = 1080

# ---------------------------------------------------------------------------
# YT / TikTok player detection constants
# ---------------------------------------------------------------------------
YT_CHROME_TOP   = 152   # rows 0-151: browser tabs + YT header + search bar
YT_CHROME_BOT   = 32    # rows 1048-1079: YT title/channel/progress bar
YT_PAD_X        = 4     # inset from player edge (trims browser border)
YT_PAD_Y        = 4     # inset from player edge (trims browser border)

# ---------------------------------------------------------------------------
# Fixed standard YT Shorts player crop (measured from source recordings).
# x=780, w=503 excludes the left sidebar and the like/comment panel on the right.
# Rows 152-1047 = 896px of actual video content.
#
# YT renders Shorts at three observed player widths (in 1920px desktop half):
#   Standard : x≈780, w≈503  ← current fixed crop targets this
#   Medium   : x≈690, w≈760  (wider player, like panel pushed right)
#   Large    : x≈620, w≈920  (near-fullwidth, like panel overlaid on edge)
#
# TODO (future): Re-enable dynamic detection using panel anchors instead of
# brightness contrast. Strategy:
#   1. Detect like/comment panel (dark column, always at player right edge)
#   2. Detect left sidebar (dark, fixed ~120px from desktop left)
#   3. Derive x = sidebar_right, w = panel_left - sidebar_right
#   This handles all three sizes automatically. Vertical bounds stay fixed.
# ---------------------------------------------------------------------------
YT_PLAYER_X = 780   # left edge of player in desktop-half coordinates
YT_PLAYER_W = 503   # player width (right edge = 1283)
YT_PLAYER_H = 896   # rows 152-1047 (measured)

_FB_DESK_W = YT_PLAYER_W
_FB_DESK_H = YT_PLAYER_H
_FB_DESK_X = SRC_DESKTOP_X + YT_PLAYER_X
_FB_DESK_Y = YT_CHROME_TOP

_FB_CAM_W = 1200
_FB_CAM_H = SRC_H
_FB_CAM_X = SRC_WEBCAM_X + (SRC_WEBCAM_W - _FB_CAM_W) // 2
_FB_CAM_Y = 0


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _emit_progress(percent: int, stage: str) -> None:
    print(json.dumps({"progress": percent, "stage": stage}), flush=True)


def _detect_encoder() -> Tuple[str, List[str]]:
    """Auto-detect best encoder: NVENC > QSV > AMF > CPU."""
    candidates = [
        ("h264_nvenc", ["-preset", "p4", "-cq", "23", "-b:v", "0"]),
        ("h264_qsv",   ["-preset", "medium", "-global_quality", "23"]),
        ("h264_amf",   ["-quality", "balanced", "-rc", "cqp",
                        "-qp_i", "23", "-qp_p", "23"]),
    ]
    for enc, args in candidates:
        try:
            r = subprocess.run(
                ["ffmpeg", "-hide_banner", "-f", "lavfi",
                 "-i", "nullsrc=s=64x64:d=0.1", "-c:v", enc, "-f", "null", "-"],
                capture_output=True, timeout=10,
            )
            if r.returncode == 0:
                log.info("Using GPU encoder: %s", enc)
                return enc, args
        except Exception:
            continue
    log.info("Using CPU encoder: libx264")
    return "libx264", ["-preset", "fast", "-crf", "23"]


def _extract_frame(video_path: str, timestamp: float,
                   crop_filter: str = "") -> Optional[Any]:
    """
    Extract one grayscale frame via FFmpeg.
    Returns numpy array (H, W) or None on failure.
    """
    import cv2
    import numpy as np

    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
        tmp_path = tmp.name

    vf = crop_filter if crop_filter else "copy"
    cmd = [
        "ffmpeg", "-hide_banner", "-y",
        "-ss", str(max(0.0, timestamp)),
        "-i", video_path,
        "-vf", vf,
        "-frames:v", "1",
        tmp_path,
    ]
    try:
        subprocess.run(cmd, capture_output=True, timeout=15)
        frame = cv2.imread(tmp_path)
        if frame is not None:
            return cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    except Exception as exc:
        log.debug("Frame extraction failed @ %.1fs: %s", timestamp, exc)
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
    return None


# ---------------------------------------------------------------------------
# Desktop crop detection
# ---------------------------------------------------------------------------

def _detect_yt_player(
    video_path: str,
    sample_time: Union[float, List[float]],
    auto_detect_player: bool = False,
) -> Optional[Tuple[int, int, int, int]]:
    """
    Return the YT Shorts player crop position.

    If auto_detect_player is False, returns the fixed standard crop.
    If True, attempts to find the player dynamically using dark-column anchors
    (the left sidebar and the right like/comment panel) which are reliable
    regardless of video content.

    Returns (x, y, w, h) in desktop-half coordinates.
    """
    fixed_result = (YT_PLAYER_X, YT_CHROME_TOP, YT_PLAYER_W, YT_PLAYER_H)

    if not auto_detect_player:
        log.info("YT player: fixed crop %dx%d @ (%d,%d)",
                 YT_PLAYER_W, YT_PLAYER_H, YT_PLAYER_X, YT_CHROME_TOP)
        return fixed_result

    # Dynamic detection strategy:
    # 1. Sample frames at 25%, 50%, 75%
    # 2. For each frame, find left sidebar (dark column ~x=120) and right panel
    # 3. Derive x and w. Use majority vote to avoid transition/black frames.

    import numpy as np

    sample_times = sample_time if isinstance(sample_time, list) else [sample_time]
    crop_filter = f"crop={SRC_DESKTOP_W}:{YT_PLAYER_H}:{SRC_DESKTOP_X}:{YT_CHROME_TOP}"

    results = []

    for t in sample_times:
        gray = _extract_frame(video_path, t, crop_filter)
        if gray is None:
            continue

        try:
            # Mean brightness of each column in the player band (0-255)
            col_brightness = np.mean(gray, axis=0)

            # Smooth slightly to ignore 1px noise
            kernel_size = 5
            kernel = np.ones(kernel_size) / kernel_size
            smoothed = np.convolve(col_brightness, kernel, mode='same')
            
            # Find transitions between dark (<40) and bright (>40)
            is_bright = smoothed > 40
            transitions = np.diff(is_bright.astype(int))
            
            left_edges = np.where(transitions == 1)[0] + 1
            right_edges = np.where(transitions == -1)[0] + 1
            
            best_x = None
            best_w = None
            
            # The player's left edge should be roughly between x=450 and x=950
            # (Standard ~780, Medium ~690, Large ~620)
            valid_lefts = [lx for lx in left_edges if 450 <= lx <= 950]
            
            for lx in valid_lefts:
                # Find the first right edge after this left edge
                rights = [rx for rx in right_edges if rx > lx]
                if rights:
                    rx = rights[0]
                    w = rx - lx
                    # Valid player widths are usually between 400 and 1000
                    if 400 <= w <= 1000:
                        best_x = lx
                        best_w = w
                        break

            if best_x is not None and best_w is not None:
                results.append((int(best_x), int(best_w)))
                log.debug("YT player detect: found %dx%d @ x=%d at t=%.1f", best_w, YT_PLAYER_H, best_x, t)
            else:
                log.debug("YT player detect: no valid player found at t=%.1f", t)

        except Exception as exc:
            log.debug("YT player detect error at t=%.1f: %s", t, exc)

    if not results:
        log.warning("YT player auto-detect failed (no valid frames), using fixed crop")
        return fixed_result

    # Majority vote: group by similar bounds (within 20px)
    clusters = []
    for x, w in results:
        matched = False
        for cluster in clusters:
            cx, cw, count = cluster
            if abs(x - cx) <= 20 and abs(w - cw) <= 20:
                # Update cluster average
                n = count + 1
                cluster[0] = (cx * count + x) / n
                cluster[1] = (cw * count + w) / n
                cluster[2] = n
                matched = True
                break
        if not matched:
            clusters.append([x, w, 1])

    # Find largest cluster
    best_cluster = max(clusters, key=lambda c: c[2])
    best_x, best_w, count = best_cluster

    # Require at least 2 frames to agree if we sampled 3
    if len(sample_times) >= 3 and count < 2:
        log.warning("YT player auto-detect ambiguous (no majority vote), using fixed crop. Results: %s", results)
        return fixed_result

    log.info("YT player auto-detect: found %dx%d @ (%d,%d) (from %d/%d frames)",
             int(best_w), YT_PLAYER_H, int(best_x), YT_CHROME_TOP, count, len(sample_times))
    
    return (int(best_x), YT_CHROME_TOP, int(best_w), YT_PLAYER_H)


def _detect_desktop_crop(
    video_path: str,
    sample_time: Union[float, List[float]],
    platform: str = "",
    auto_detect_player: bool = False,
) -> Tuple[int, int, int, int]:
    """
    Return (crop_w, crop_h, full_x, full_y) in full-frame coordinates.

    Platforms:
      yt / tiktok  — brightness-contrast player detection
      reddit / twitter — center column (fixed margin)
      generic / ""  — full desktop half
    """
    plat = (platform or "").lower()

    # ---- YT / TikTok -------------------------------------------------------
    if plat in ("yt", "tiktok"):
        result = _detect_yt_player(video_path, sample_time, auto_detect_player)
        if result is not None:
            px, py, pw, ph = result
            # Inset by PAD pixels on all sides to trim the browser border
            px = px + YT_PAD_X
            py = py + YT_PAD_Y
            pw = pw - 2 * YT_PAD_X
            ph = ph - 2 * YT_PAD_Y
            full_x = SRC_DESKTOP_X + px
            log.info("YT/TT crop: %dx%d @ full-frame (%d,%d)", pw, ph, full_x, py)
            return (pw, ph, full_x, py)
        log.warning("YT/TT player detection failed, using fallback")

    # ---- Reddit / Twitter --------------------------------------------------
    elif plat in ("reddit", "twitter"):
        margin_frac = 0.15 if plat == "reddit" else 0.20
        margin = int(SRC_DESKTOP_W * margin_frac)
        pw = SRC_DESKTOP_W - 2 * margin
        ph = SRC_H
        full_x = SRC_DESKTOP_X + margin
        log.info("%s center-column crop: %dx%d @ full-frame (%d,0)", plat, pw, ph, full_x)
        return (pw, ph, full_x, 0)

    # ---- Generic / fallback ------------------------------------------------
    log.info("Generic crop: full desktop half")
    return (_FB_DESK_W, _FB_DESK_H, _FB_DESK_X, _FB_DESK_Y)


# ---------------------------------------------------------------------------
# Webcam crop detection
# ---------------------------------------------------------------------------

def _detect_webcam_crop(
    video_path: str,
    sample_time: float,
) -> Tuple[int, int, int, int]:
    """
    Creator-centered webcam crop.

    Strategy (no face detection required):
      1. Sample 3 frames around sample_time.
      2. For each frame, compute per-column activity = mean(brightness) + std.
         The creator's body/face region has the highest activity.
      3. Find the peak activity column and center the crop there.
      4. Use median center across samples for stability.

    Falls back to center crop if extraction fails.
    Returns (crop_w, crop_h, full_x, full_y) in full-frame coordinates.
    """
    import numpy as np

    # Output webcam section is landscape: OUT_W x WEBCAM_H = 1080 x 520.
    # Source webcam half is 1920 x 1080.
    # Use full source width, crop height to match output aspect:
    #   crop_h = SRC_WEBCAM_W * WEBCAM_H / OUT_W = 1920 * 520 / 1080 ≈ 924px
    # This gives a 1920x924 crop that scales cleanly to 1080x520.
    crop_w = SRC_WEBCAM_W
    crop_h = min(SRC_H, int(SRC_WEBCAM_W * WEBCAM_H / OUT_W))
    # Vertical center in the 1080px source (0 when crop_h == SRC_H)
    crop_y_offset = max(0, (SRC_H - crop_h) // 2)

    # Extract frames from the full webcam half for activity analysis
    crop_filter = f"crop={SRC_WEBCAM_W}:{SRC_H}:{SRC_WEBCAM_X}:0"

    sample_times = [
        max(0.5, sample_time - 1.5),
        max(0.5, sample_time),
        max(0.5, sample_time + 1.5),
    ]

    centers: List[int] = []

    for t in sample_times:
        gray = _extract_frame(video_path, t, crop_filter)
        if gray is None:
            continue
        try:
            # Crop to the vertical band we'll actually use
            inner = gray[crop_y_offset:crop_y_offset + crop_h, :]
            # Activity = brightness + std — peaks where person/face is
            col_activity = np.mean(inner, axis=0).astype(float) + np.std(inner, axis=0)
            # Smooth with wide kernel (200px) to find person region, not noise
            kernel = np.ones(200) / 200
            smoothed = np.convolve(col_activity, kernel, mode="same")
            peak_col = int(np.argmax(smoothed))
            centers.append(peak_col)
        except Exception as exc:
            log.debug("Webcam activity detection error: %s", exc)

    if centers:
        person_cx = int(np.median(centers))
        # crop_w = SRC_WEBCAM_W (full width), so crop_x is always 0
        # The centering is via crop_y_offset (vertical)
        full_x = SRC_WEBCAM_X
        log.info("Webcam: activity-centered crop %dx%d @ (%d,%d) [cx=%d, %d samples]",
                 crop_w, crop_h, full_x, crop_y_offset, person_cx, len(centers))
        return (crop_w, crop_h, full_x, crop_y_offset)

    log.info("Webcam: using fallback center crop")
    return (SRC_WEBCAM_W, int(SRC_WEBCAM_W * WEBCAM_H / OUT_W),
            SRC_WEBCAM_X, (SRC_H - int(SRC_WEBCAM_W * WEBCAM_H / OUT_W)) // 2)


# ---------------------------------------------------------------------------
# Single clip export
# ---------------------------------------------------------------------------

def export_clip(
    video_path: str,
    clip_start: float,
    clip_end: float,
    output_path: str,
    mic_track: int = 0,
    desktop_track: int = 1,
    mic_volume: float = 1.0,
    desktop_volume: float = 0.8,
    enable_captions: bool = False,
    enable_face_zoom: bool = False,
    caption_font_size: int = 80,
    caption_font_name: str = "Komika Axis",
    whisper_model_size: str = "base",
    platform: str = "",
    desktop_fill: str = "blur",
    auto_detect_player: bool = False,
) -> bool:
    """
    Export a single clip as a 9:16 vertical reaction short.

    Layout:
      Top    DESKTOP_H px — desktop content (player only, no chrome)
      Bottom WEBCAM_H  px — creator webcam (face-centered)

    desktop_fill:
      "blur"     — scale to fit height, blur-pad the sides (default, no distortion)
      "stretch"  — scale to fill full width+height, center-crop (top/bottom content lost)
      "wstretch" — scale width to fill OUT_W, stretch height to DESKTOP_H (no crop,
                   slight vertical distortion only — everything visible)

    Audio: mic + desktop mixed.
    Output: 1080 x 1920 @ 30 fps.
    """
    duration = clip_end - clip_start
    if duration <= 0:
        log.error("Invalid clip duration: %.3f", duration)
        return False

    encoder, enc_args = _detect_encoder()

    # Sample at 25%, 50%, 75% of clip for detection
    mid = clip_start + duration * 0.50
    q1  = clip_start + duration * 0.25
    q3  = clip_start + duration * 0.75

    log.info("Detecting crops for clip [%.1f-%.1f] platform=%s", clip_start, clip_end, platform or "generic")

    desk_w, desk_h, desk_x, desk_y = _detect_desktop_crop(video_path, [q1, mid, q3], platform, auto_detect_player)
    cam_w,  cam_h,  cam_x,  cam_y  = _detect_webcam_crop(video_path, mid)

    # --- Optional: transcription for captions / face zoom ---
    words = None
    if enable_captions or enable_face_zoom:
        try:
            from .transcriber import transcribe_clip
            words = transcribe_clip(
                video_path, clip_start, clip_end,
                mic_track=mic_track, model_size=whisper_model_size,
            )
            log.info("Transcribed %d words", len(words) if words else 0)
        except Exception as exc:
            log.warning("Transcription failed: %s", exc)

    # --- Face zoom ---
    zoom_enable_expr = None
    from .webcam_physics import DEFAULT_ZOOM_FACTOR
    zoom_factor = DEFAULT_ZOOM_FACTOR
    if enable_face_zoom:
        try:
            from .webcam_physics import (
                generate_zoom_schedule,
                generate_zoom_schedule_no_speech,
                generate_zoom_enable_expr,
            )
            zoom_values = (
                generate_zoom_schedule(words=words, clip_duration=duration, fps=30)
                if words else
                generate_zoom_schedule_no_speech(clip_duration=duration, fps=30)
            )
            zoom_enable_expr = generate_zoom_enable_expr(zoom_values, fps=30)
        except Exception as exc:
            log.warning("Face zoom failed: %s", exc)

    # --- Captions ---
    ass_path = None
    if enable_captions and words:
        try:
            from .subtitle_engine import generate_ass_subtitles, write_ass_file
            ass_content = generate_ass_subtitles(
                words, font_name=caption_font_name, font_size=caption_font_size,
            )
            ass_path = write_ass_file(ass_content)
        except Exception as exc:
            log.warning("Caption generation failed: %s", exc)

    # --- Build FFmpeg filter_complex ---
    if desktop_fill == "stretch":
        # Stretch-fill: scale to fill full OUT_W x DESKTOP_H, center-crop.
        # Fills the frame completely — some top/bottom content may be lost.
        desktop_filter = (
            f"[0:v]crop={desk_w}:{desk_h}:{desk_x}:{desk_y},"
            f"scale={OUT_W}:{DESKTOP_H}:force_original_aspect_ratio=increase:flags=lanczos,"
            f"crop={OUT_W}:{DESKTOP_H}:(ow-iw)/2:(oh-ih)/2,"
            f"setsar=1:1[desktop];"
        )
        log.info("Desktop fill: stretch (scale+crop to %dx%d)", OUT_W, DESKTOP_H)
    elif desktop_fill == "wstretch":
        # Width-stretch: scale width to OUT_W (preserving AR → height stays ~888),
        # then stretch height to DESKTOP_H. No cropping, no content loss.
        # Vertical distortion only — faces/text get slightly taller.
        desktop_filter = (
            f"[0:v]crop={desk_w}:{desk_h}:{desk_x}:{desk_y},"
            f"scale={OUT_W}:-2:flags=lanczos,"
            f"scale={OUT_W}:{DESKTOP_H}:flags=lanczos,"
            f"setsar=1:1[desktop];"
        )
        log.info("Desktop fill: wstretch (width-fill + vertical stretch to %dx%d)", OUT_W, DESKTOP_H)
    else:
        # Blur pillarbox: scale to fit height, blur-pad the sides (default).
        # No content is cropped — full player visible, blurred sides fill gaps.
        desktop_filter = (
            f"[0:v]crop={desk_w}:{desk_h}:{desk_x}:{desk_y},split=2[desk_fg][desk_bg];"
            f"[desk_bg]scale={OUT_W}:{DESKTOP_H}:force_original_aspect_ratio=increase:flags=lanczos,"
            f"crop={OUT_W}:{DESKTOP_H},"
            f"gblur=sigma=30[desk_blur];"
            f"[desk_fg]scale=-2:{DESKTOP_H}:flags=lanczos[desk_sharp];"
            f"[desk_blur][desk_sharp]overlay=(W-w)/2:0,"
            f"setsar=1:1[desktop];"
        )
        log.info("Desktop fill: blur pillarbox")

    # Webcam stream: crop → scale to fill OUT_W x WEBCAM_H
    if zoom_enable_expr:
        zw = int(cam_w / zoom_factor)
        zh = int(cam_h / zoom_factor)
        zx = cam_x + (cam_w - zw) // 2
        zy = cam_y + (cam_h - zh) // 2
        webcam_filter = (
            f"[0:v]crop={cam_w}:{cam_h}:{cam_x}:{cam_y},"
            f"scale={OUT_W}:{WEBCAM_H}:flags=lanczos,setsar=1:1[wcam_n];"
            f"[0:v]crop={zw}:{zh}:{zx}:{zy},"
            f"scale={OUT_W}:{WEBCAM_H}:flags=lanczos,setsar=1:1[wcam_z];"
            f"[wcam_n][wcam_z]overlay=0:0:enable='{zoom_enable_expr}'[webcam];"
        )
    else:
        webcam_filter = (
            f"[0:v]crop={cam_w}:{cam_h}:{cam_x}:{cam_y},"
            f"scale={OUT_W}:{WEBCAM_H}:flags=lanczos,setsar=1:1[webcam];"
        )

    # Stack + optional captions
    stack = "[desktop][webcam]vstack=inputs=2,setsar=1:1"
    if ass_path:
        safe_ass = ass_path.replace("\\", "/").replace(":", "\\:")
        stack += f",ass='{safe_ass}'"
    stack += "[vout];"

    # Audio mix
    audio = (
        f"[0:a:{mic_track}]volume={mic_volume}[mic];"
        f"[0:a:{desktop_track}]volume={desktop_volume}[desk];"
        f"[mic][desk]amix=inputs=2:duration=shortest[aout]"
    )

    filter_complex = desktop_filter + webcam_filter + stack + audio

    log.info("Desktop crop: %dx%d @ (%d,%d)", desk_w, desk_h, desk_x, desk_y)
    log.info("Webcam  crop: %dx%d @ (%d,%d)", cam_w, cam_h, cam_x, cam_y)
    log.debug("filter_complex:\n%s", filter_complex)

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)

    cmd = [
        "ffmpeg", "-y",
        "-ss", str(clip_start),
        "-t", str(duration),
        "-i", video_path,
        "-filter_complex", filter_complex,
        "-map", "[vout]",
        "-map", "[aout]",
        "-c:v", encoder,
        *enc_args,
        "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart",
        "-r", "30",
        output_path,
    ]

    log.info("Exporting [%.1f-%.1f] → %s", clip_start, clip_end, output_path)
    try:
        result = subprocess.run(cmd, capture_output=True, timeout=600)
        if result.returncode != 0:
            stderr = result.stderr.decode(errors="replace")[-1500:]
            log.error("FFmpeg failed:\n%s", stderr)
            return False
        log.info("Exported: %s (%.1fs)", output_path, duration)
        return True
    except subprocess.TimeoutExpired:
        log.error("Export timed out after 600s")
        return False
    except Exception as exc:
        log.error("Export error: %s", exc)
        return False
    finally:
        if ass_path:
            try:
                os.unlink(ass_path)
            except OSError:
                pass


# ---------------------------------------------------------------------------
# Batch export
# ---------------------------------------------------------------------------

def export_clips_batch(
    video_path: str,
    clips: List[Dict[str, Any]],
    output_dir: str,
    session_id: str,
    mic_track: int = 0,
    desktop_track: int = 1,
    mic_volume: float = 1.0,
    desktop_volume: float = 0.8,
    enable_captions: bool = False,
    enable_face_zoom: bool = False,
    caption_font_size: int = 80,
    caption_font_name: str = "Komika Axis",
    whisper_model_size: str = "base",
    desktop_fill: str = "wstretch",
    auto_detect_player: bool = False,
) -> List[Dict[str, Any]]:
    """
    Export multiple clips from a session.
    Returns list of {clip_id, output_path, success} dicts.
    """
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    total = len(clips)
    results = []

    _emit_progress(0, f"Exporting 0/{total} clips")

    for i, clip in enumerate(clips):
        clip_id  = clip.get("id", f"clip_{i:03d}")
        platform = clip.get("platform", "")
        start_s  = f"{clip['clip_start']:.0f}s"
        out_name = f"{session_id}_{i + 1:03d}_{start_s}.mp4"
        out_path = os.path.join(output_dir, out_name)

        _emit_progress(
            int(i / total * 100),
            f"Exporting {i + 1}/{total}: {out_name}",
        )

        success = export_clip(
            video_path=video_path,
            clip_start=clip["clip_start"],
            clip_end=clip["clip_end"],
            output_path=out_path,
            mic_track=mic_track,
            desktop_track=desktop_track,
            mic_volume=mic_volume,
            desktop_volume=desktop_volume,
            enable_captions=enable_captions,
            enable_face_zoom=enable_face_zoom,
            caption_font_size=caption_font_size,
            caption_font_name=caption_font_name,
            whisper_model_size=whisper_model_size,
            desktop_fill=desktop_fill,
            auto_detect_player=auto_detect_player,
            platform=platform,
        )

        results.append({
            "clip_id":     clip_id,
            "output_path": out_path if success else None,
            "success":     success,
        })

    exported = sum(1 for r in results if r["success"])
    _emit_progress(100, f"Done — {exported}/{total} exported")
    return results
