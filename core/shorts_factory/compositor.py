"""
9:16 Compositor for Shorts Factory.

Exports individual clips as vertical reaction shorts:
  - Desktop content (pure video extraction) on top ~65%
  - Webcam (face-centered crop) on bottom ~35%
  - Mixed audio from mic + desktop tracks

Source layout: 3840x1080 canvas, webcam left 1920x1080, desktop right 1920x1080.
Pure video extraction pipeline:
  1. Multi-threshold portrait container detection (connected components)
  2. Multi-frame motion analysis to isolate actual video from static UI
  3. Black bar stripping (letterbox + pillarbox removal)
  → Result: tightest possible crop of just the video content

Uses FFmpeg for all processing. GPU encoder with CPU fallback.
Progress emitted as JSON lines to stdout.
"""

from __future__ import annotations

import json
import logging
import os
import subprocess
import shutil
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

log = logging.getLogger(__name__)

# Output dimensions (9:16)
OUT_W = 1080
OUT_H = 1920

# Layout split
DESKTOP_H = int(OUT_H * 0.65)  # 1248px — top portion
WEBCAM_H = OUT_H - DESKTOP_H   # 672px  — bottom portion

# Source canvas (3840x1080)
SRC_WEBCAM_X = 0
SRC_WEBCAM_W = 1920
SRC_DESKTOP_X = 1920
SRC_DESKTOP_W = 1920
SRC_H = 1080

# Fallback crop values (used if auto-detection fails)
FALLBACK_SHORTS_CROP_W = 608
FALLBACK_SHORTS_CROP_H = SRC_H
FALLBACK_SHORTS_CROP_X = SRC_DESKTOP_X + (SRC_DESKTOP_W - FALLBACK_SHORTS_CROP_W) // 2
FALLBACK_SHORTS_CROP_Y = 0

FALLBACK_WEBCAM_CROP_W = 1200
FALLBACK_WEBCAM_CROP_H = SRC_H
FALLBACK_WEBCAM_CROP_X = SRC_WEBCAM_X + (SRC_WEBCAM_W - FALLBACK_WEBCAM_CROP_W) // 2
FALLBACK_WEBCAM_CROP_Y = 0


# ---------------------------------------------------------------------------
# Progress
# ---------------------------------------------------------------------------

def _emit_progress(percent: int, stage: str) -> None:
    print(json.dumps({"progress": percent, "stage": stage}), flush=True)


# ---------------------------------------------------------------------------
# Smart detection: Pure video extraction (motion + black-bar removal)
# ---------------------------------------------------------------------------

# Detection tuning constants
CONTAINER_MAX_W = 1000      # Max width for portrait container search
CONTAINER_MIN_W = 200       # Min width for portrait container search
CONTAINER_MIN_H = 400       # Min height for portrait container search
CONTAINER_MIN_ASPECT = 1.2  # Min h/w for container (portrait)
MOTION_THRESHOLD = 15       # Pixel change threshold for motion detection
BLACK_BAR_BRIGHTNESS = 30   # Max mean brightness for a row/col to be "black"
BLACK_BAR_MAX_FRAC = 0.30   # Max fraction of width/height that can be black bar
MIN_VIDEO_W = 150           # Minimum pure video width after bar removal
MIN_VIDEO_H = 300           # Minimum pure video height after bar removal


def _extract_desktop_frame(video_path: str, sample_time: float):
    """Extract a single frame of the desktop half. Returns (frame, gray) or (None, None)."""
    import cv2

    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
        tmp_path = tmp.name

    cmd = [
        "ffmpeg", "-hide_banner", "-y",
        "-ss", str(max(0, sample_time)),
        "-i", video_path,
        "-vf", f"crop={SRC_DESKTOP_W}:{SRC_H}:{SRC_DESKTOP_X}:0",
        "-frames:v", "1",
        tmp_path,
    ]
    subprocess.run(cmd, capture_output=True, timeout=15)

    frame = cv2.imread(tmp_path)
    try:
        os.unlink(tmp_path)
    except OSError:
        pass

    if frame is None:
        return None, None

    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    return frame, gray


def _extract_desktop_frames(video_path: str, center_time: float, count: int = 3, spacing: float = 0.5):
    """
    Extract multiple frames from the desktop half for motion analysis.
    Returns list of (frame_bgr, frame_gray) tuples.
    """
    frames = []
    half_span = (count - 1) * spacing / 2
    for i in range(count):
        t = center_time - half_span + i * spacing
        frame, gray = _extract_desktop_frame(video_path, max(0.1, t))
        if frame is not None:
            frames.append((frame, gray))
    return frames


def _find_portrait_component(gray, threshold: int) -> Optional[Tuple[int, int, int, int]]:
    """
    Threshold the grayscale image, find connected components, and return
    the best portrait-oriented rectangle (w, h, x, y) in desktop-half coords.

    Returns None if no qualifying region found.
    """
    import cv2
    import numpy as np

    _, binary = cv2.threshold(gray, threshold, 255, cv2.THRESH_BINARY)

    # Small kernel to clean noise WITHOUT merging distant regions
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
    closed = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, kernel)

    n_labels, labels, stats, centroids = cv2.connectedComponentsWithStats(closed)
    if n_labels <= 1:
        return None

    best_area = 0
    best_region = None

    for i in range(1, n_labels):
        x = stats[i, cv2.CC_STAT_LEFT]
        y = stats[i, cv2.CC_STAT_TOP]
        w = stats[i, cv2.CC_STAT_WIDTH]
        h = stats[i, cv2.CC_STAT_HEIGHT]
        area = stats[i, cv2.CC_STAT_AREA]

        # HARD constraints: must be portrait, bounded width, tall enough
        if w < CONTAINER_MIN_W or w > CONTAINER_MAX_W:
            continue
        if h < CONTAINER_MIN_H:
            continue
        aspect = h / max(w, 1)
        if aspect < CONTAINER_MIN_ASPECT:
            continue

        if area > best_area:
            best_area = area
            best_region = (w, h, x, y)

    return best_region


def _strip_black_bars(gray_roi) -> Tuple[int, int, int, int]:
    """
    Detect and remove black bars (letterbox / pillarbox) from an ROI.

    Scans inward from each edge looking for rows/columns whose mean brightness
    exceeds BLACK_BAR_BRIGHTNESS. Returns (x, y, w, h) offsets relative to the ROI.
    """
    import numpy as np

    h, w = gray_roi.shape

    max_left  = int(w * BLACK_BAR_MAX_FRAC)
    max_right = int(w * BLACK_BAR_MAX_FRAC)
    max_top   = int(h * BLACK_BAR_MAX_FRAC)
    max_bot   = int(h * BLACK_BAR_MAX_FRAC)

    # Scan from left
    left = 0
    for c in range(max_left):
        if np.mean(gray_roi[:, c]) > BLACK_BAR_BRIGHTNESS:
            left = c
            break
    else:
        left = 0  # entire range was black — don't trim

    # Scan from right
    right = w
    for c in range(w - 1, w - 1 - max_right, -1):
        if np.mean(gray_roi[:, c]) > BLACK_BAR_BRIGHTNESS:
            right = c + 1
            break
    else:
        right = w

    # Scan from top
    top = 0
    for r in range(max_top):
        if np.mean(gray_roi[r, :]) > BLACK_BAR_BRIGHTNESS:
            top = r
            break
    else:
        top = 0

    # Scan from bottom
    bot = h
    for r in range(h - 1, h - 1 - max_bot, -1):
        if np.mean(gray_roi[r, :]) > BLACK_BAR_BRIGHTNESS:
            bot = r + 1
            break
    else:
        bot = h

    rw = right - left
    rh = bot - top

    # Safety: don't return something too small
    if rw < MIN_VIDEO_W or rh < MIN_VIDEO_H:
        log.debug("Black bar strip result too small (%dx%d), keeping full ROI", rw, rh)
        return (0, 0, w, h)

    return (left, top, rw, rh)


def _refine_with_motion(
    frames: list,
    cx: int, cy: int, cw: int, ch: int,
) -> Tuple[int, int, int, int]:
    """
    Use motion analysis across multiple frames to find the actual video
    content within a detected container. Returns refined (x, y, w, h)
    in desktop-half coords.

    Static pixels (UI, bars) will have no motion; moving pixels are the video.
    Falls back to the original container if motion detection is inconclusive.
    """
    import cv2
    import numpy as np

    if len(frames) < 2:
        return (cx, cy, cw, ch)

    # Accumulate motion mask across frame pairs
    roi_h, roi_w = ch, cw
    motion_accum = np.zeros((roi_h, roi_w), dtype=np.float32)

    for i in range(1, len(frames)):
        _, prev_gray = frames[i - 1]
        _, curr_gray = frames[i]

        prev_roi = prev_gray[cy:cy + ch, cx:cx + cw]
        curr_roi = curr_gray[cy:cy + ch, cx:cx + cw]

        diff = cv2.absdiff(prev_roi, curr_roi)
        motion_accum += (diff > MOTION_THRESHOLD).astype(np.float32)

    # Normalize: fraction of frame-pairs that had motion at each pixel
    n_pairs = len(frames) - 1
    motion_frac = motion_accum / n_pairs

    # Threshold: pixel had motion in at least 30% of frame pairs
    motion_mask = (motion_frac >= 0.3).astype(np.uint8) * 255

    # Check if there's enough motion to be meaningful
    motion_ratio = np.sum(motion_mask > 0) / (roi_h * roi_w)
    if motion_ratio < 0.02:
        log.debug("Motion ratio %.3f too low, skipping motion refinement", motion_ratio)
        return (cx, cy, cw, ch)

    # Morphological close to connect nearby motion areas
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (15, 15))
    motion_closed = cv2.morphologyEx(motion_mask, cv2.MORPH_CLOSE, kernel)

    # Find bounding box of all motion
    coords = cv2.findNonZero(motion_closed)
    if coords is None:
        return (cx, cy, cw, ch)

    mx, my, mw, mh = cv2.boundingRect(coords)

    # Add small padding to not clip video edges
    pad = 8
    mx = max(0, mx - pad)
    my = max(0, my - pad)
    mw = min(cw - mx, mw + 2 * pad)
    mh = min(ch - my, mh + 2 * pad)

    # Safety check
    if mw < MIN_VIDEO_W or mh < MIN_VIDEO_H:
        log.debug("Motion bbox too small (%dx%d), keeping container", mw, mh)
        return (cx, cy, cw, ch)

    log.debug("Motion refined: container %dx%d → video %dx%d (motion %.1f%%)",
              cw, ch, mw, mh, motion_ratio * 100)

    return (cx + mx, cy + my, mw, mh)


def _identify_platform(gray_frame):
    """Identify platform based on visual layout characteristics."""
    import numpy as np
    h, w = gray_frame.shape
    
    # Check left side for YouTube sidebar (dark, distinctive)
    left_200 = gray_frame[:, :200]
    left_dark_ratio = np.sum(left_200 < 60) / left_200.size
    left_has_icons = np.std(left_200) > 25
    
    # Check for YouTube Studio analytics (Scorecard panel at ~250-600px)
    mid_left = gray_frame[:, 250:650]
    mid_left_dark = np.sum(mid_left < 50) / mid_left.size
    mid_left_bright_spots = np.sum(mid_left > 200) / mid_left.size
    
    # Check center area for video content (bright, high variance)
    center = gray_frame[:, 600:1200]
    center_variance = np.std(center)
    center_bright_ratio = np.sum(center > 100) / center.size
    
    # Platform detection logic
    if left_dark_ratio > 0.7 and left_has_icons:
        # YouTube-like sidebar detected
        if mid_left_dark > 0.6 and mid_left_bright_spots > 0.05:
            # Dark panel with bright text/numbers = Analytics
            return "youtube_studio_analytics"
        elif center_variance > 40 and center_bright_ratio > 0.3:
            # High variance center = video playing
            return "youtube_watch"
    
    # Check for TikTok (very dark sides, bright center video)
    left_quarter = gray_frame[:, :w//4]
    right_quarter = gray_frame[:, 3*w//4:]
    sides_dark = (np.mean(left_quarter) < 40) and (np.mean(right_quarter) < 40)
    center_bright = np.mean(center) > 80
    
    if sides_dark and center_bright and center_variance > 50:
        return "tiktok"
    
    # Check for Twitter/X (distinctive layout)
    col_400_800 = gray_frame[:, 400:800]
    if np.std(col_400_800) > 35 and np.mean(col_400_800) > 70:
        return "twitter_x"
    
    # Default to unknown
    return "unknown"


def _detect_desktop_content(
    video_path: str,
    sample_time: float,
) -> Tuple[int, int, int, int]:
    """
    FIXED desktop crop detection with proper video player isolation.
    
    Strategy:
    1. Platform detection (YouTube, TikTok, etc.)
    2. Find peak brightness (center of video player)
    3. Expand outward until sharp brightness drop (edge of video)
    4. Trim very dark edges (Scorecard panel, action rail)
    5. Add safety margin to ensure no UI leakage
    6. Return crop that fills desktop section (1080x1248 output)
    
    Returns (crop_w, crop_h, crop_x, crop_y) in full-frame coordinates.
    """
    try:
        import cv2
        import numpy as np
    except ImportError:
        log.warning("OpenCV not available, using fallback desktop crop")
        return (FALLBACK_SHORTS_CROP_W, FALLBACK_SHORTS_CROP_H,
                FALLBACK_SHORTS_CROP_X + SRC_DESKTOP_X, FALLBACK_SHORTS_CROP_Y)
    
    BROWSER_UI_MIN_Y = 100  # Skip browser UI
    
    try:
        # Extract frame
        _, gray = _extract_desktop_frame(video_path, sample_time)
        if gray is None:
            log.warning("Frame extraction failed, using fallback")
            return (FALLBACK_SHORTS_CROP_W, FALLBACK_SHORTS_CROP_H,
                    FALLBACK_SHORTS_CROP_X + SRC_DESKTOP_X, FALLBACK_SHORTS_CROP_Y)
        
        h, w = gray.shape
        log.info("Desktop frame: %dx%d", w, h)
        
        # Platform detection
        platform = _identify_platform(gray)
        log.info("Platform: %s", platform)
        
        # Skip browser UI (top 100px minimum)
        safe_gray = gray[BROWSER_UI_MIN_Y:, :]
        safe_h = safe_gray.shape[0]
        
        # Find bright columns (video player)
        col_brightness = np.mean(safe_gray, axis=0)
        
        # Step 1: Find the peak brightness location (center of video)
        peak_idx = np.argmax(col_brightness)
        peak_brightness = col_brightness[peak_idx]
        
        log.debug("Peak brightness: %.1f @ x=%d", peak_brightness, peak_idx)
        
        # Step 2: Expand left from peak until sharp drop or very dark region
        MIN_BRIGHTNESS = 35  # UI panels are typically <40
        SHARP_DROP_THRESHOLD = 50  # Drop of 50+ brightness = edge
        
        video_left = peak_idx
        prev_avg = peak_brightness
        
        for i in range(peak_idx - 1, max(0, peak_idx - 400), -1):
            current_val = col_brightness[i]
            
            if current_val < MIN_BRIGHTNESS:
                video_left = i + 1
                break
            
            window_size = 10
            if i >= window_size:
                current_avg = np.mean(col_brightness[i:i+window_size])
                if (prev_avg - current_avg) > SHARP_DROP_THRESHOLD:
                    video_left = i + window_size
                    break
                prev_avg = current_avg
            
            video_left = i
        
        # Step 3: Expand right from peak
        video_right = peak_idx
        prev_avg = peak_brightness
        
        for i in range(peak_idx + 1, min(w, peak_idx + 400)):
            current_val = col_brightness[i]
            
            if current_val < MIN_BRIGHTNESS:
                video_right = i - 1
                break
            
            window_size = 10
            if i + window_size < w:
                current_avg = np.mean(col_brightness[i:i+window_size])
                if (prev_avg - current_avg) > SHARP_DROP_THRESHOLD:
                    video_right = i - 1
                    break
                prev_avg = current_avg
            
            video_right = i
        
        video_width = video_right - video_left + 1
        video_center = (video_left + video_right) // 2
        
        log.debug("Expanded video region: x=%d to %d (w=%d)", video_left, video_right, video_width)
        
        # Step 4: Sanity check - video should be 250-700px wide (portrait videos)
        if video_width < 250:
            log.debug("Detected width %d too narrow, expanding to 350px", video_width)
            target_width = 350
            video_left = max(0, peak_idx - target_width // 2)
            video_right = min(w - 1, video_left + target_width - 1)
            video_width = video_right - video_left + 1
            video_center = (video_left + video_right) // 2
        elif video_width > 700:
            log.warning("Detected width %d too wide, using fallback 450px", video_width)
            video_width = 450
            video_left = peak_idx - 225
            video_right = peak_idx + 225
            video_center = peak_idx
        
        # Step 5: Trim very dark edges (Scorecard panel, action rail)
        if video_width > 250:
            region_brightness = col_brightness[video_left:video_right+1]
            
            # Trim from left: Scorecard is typically 20-40 brightness
            LEFT_EDGE_THRESHOLD = 45
            left_trim = 0
            for i in range(min(120, video_width // 3)):
                if region_brightness[i] < LEFT_EDGE_THRESHOLD:
                    left_trim = i + 1
                else:
                    break
            
            # Trim from right: action rail is also dark
            RIGHT_EDGE_THRESHOLD = 45
            right_trim = 0
            for i in range(min(80, video_width // 3)):
                if region_brightness[-(i+1)] < RIGHT_EDGE_THRESHOLD:
                    right_trim = i + 1
                else:
                    break
            
            if left_trim > 0 or right_trim > 0:
                log.debug("Dark edge trim: left=%dpx, right=%dpx", left_trim, right_trim)
                video_left += left_trim
                video_width -= (left_trim + right_trim)
                video_right = video_left + video_width - 1
                video_center = (video_left + video_right) // 2
            
            # Add safety margin on left to ensure NO Scorecard pixels
            LEFT_SAFETY_MARGIN = 10
            if video_width > 200:
                video_left += LEFT_SAFETY_MARGIN
                video_width -= LEFT_SAFETY_MARGIN
                log.debug("Safety margin: +%dpx from left → x=%d (w=%d)", 
                         LEFT_SAFETY_MARGIN, video_left, video_width)
        
        # Step 6: Platform-specific padding
        if platform == "youtube_studio_analytics":
            crop_w = min(video_width + 60, 550)
        elif platform in ("youtube_watch", "youtube"):
            crop_w = min(video_width + 80, 600)
        elif platform == "tiktok":
            crop_w = min(video_width + 50, 600)
        else:
            crop_w = min(video_width + 80, 650)
        
        # Compute crop
        crop_x = video_center - crop_w // 2
        crop_y = BROWSER_UI_MIN_Y
        crop_h = safe_h
        
        crop_x = max(0, min(crop_x, w - crop_w))
        
        # Row brightness refinement (trim dark top/bottom)
        crop_region = gray[crop_y:crop_y + crop_h, crop_x:crop_x + crop_w]
        row_brightness = np.mean(crop_region, axis=1)
        
        BRIGHT_ROW_THRESH = 60
        bright_rows = row_brightness > BRIGHT_ROW_THRESH
        if np.any(bright_rows):
            first_bright_row = np.argmax(bright_rows)
            last_bright_row = len(bright_rows) - np.argmax(bright_rows[::-1]) - 1
            
            crop_y += first_bright_row
            crop_h = last_bright_row - first_bright_row + 1
        
        # Aspect ratio enforcement (1080/1248 = 0.865)
        target_aspect = 1080 / 1248
        current_aspect = crop_w / crop_h
        
        if current_aspect > target_aspect:
            new_w = int(crop_h * target_aspect)
            crop_x += (crop_w - new_w) // 2
            crop_w = new_w
        
        # Final clamp
        crop_x = max(0, min(crop_x, w - crop_w))
        crop_y = max(0, min(crop_y, h - crop_h))
        crop_w = min(crop_w, w - crop_x)
        crop_h = min(crop_h, h - crop_y)
        
        # Translate to full-frame coordinates
        full_x = crop_x + SRC_DESKTOP_X
        
        log.info("FINAL DESKTOP CROP: %dx%d @ full-frame (%d,%d)", 
                 crop_w, crop_h, full_x, crop_y)
        
        return (crop_w, crop_h, full_x, crop_y)
        
    except Exception as e:
        log.warning("Desktop detection failed: %s, using fallback", e, exc_info=True)
        return (FALLBACK_SHORTS_CROP_W, FALLBACK_SHORTS_CROP_H,
                FALLBACK_SHORTS_CROP_X + SRC_DESKTOP_X, FALLBACK_SHORTS_CROP_Y)


# ---------------------------------------------------------------------------
# Smart detection: Webcam face centering
# ---------------------------------------------------------------------------

def _detect_face_center(
    video_path: str,
    sample_time: float,
) -> Tuple[int, int, int, int]:
    """
    Use OpenCV face detection to find the creator's face in the webcam half,
    then compute a crop region centered on the face.

    Returns (crop_w, crop_h, crop_x, crop_y) in full-frame coordinates.
    Falls back to center crop if no face is found.
    """
    try:
        import cv2
        import numpy as np
    except ImportError:
        log.warning("OpenCV not available, using fallback webcam crop")
        return (FALLBACK_WEBCAM_CROP_W, FALLBACK_WEBCAM_CROP_H,
                FALLBACK_WEBCAM_CROP_X, FALLBACK_WEBCAM_CROP_Y)

    try:
        # Extract a single frame at sample_time
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
            tmp_path = tmp.name

        cmd = [
            "ffmpeg", "-hide_banner", "-y",
            "-ss", str(max(0, sample_time)),
            "-i", video_path,
            "-vf", f"crop={SRC_WEBCAM_W}:{SRC_H}:{SRC_WEBCAM_X}:0",
            "-frames:v", "1",
            tmp_path,
        ]
        subprocess.run(cmd, capture_output=True, timeout=15)

        frame = cv2.imread(tmp_path)
        os.unlink(tmp_path)

        if frame is None:
            log.warning("Failed to read webcam frame, using fallback")
            return (FALLBACK_WEBCAM_CROP_W, FALLBACK_WEBCAM_CROP_H,
                    FALLBACK_WEBCAM_CROP_X, FALLBACK_WEBCAM_CROP_Y)

        # Convert to grayscale for face detection
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

        # Use Haar cascade for face detection
        cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        face_cascade = cv2.CascadeClassifier(cascade_path)
        faces = face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(80, 80))

        if len(faces) == 0:
            log.info("No face detected, using fallback webcam crop")
            return (FALLBACK_WEBCAM_CROP_W, FALLBACK_WEBCAM_CROP_H,
                    FALLBACK_WEBCAM_CROP_X, FALLBACK_WEBCAM_CROP_Y)

        # Pick the largest face (most likely the creator)
        largest = max(faces, key=lambda f: f[2] * f[3])
        fx, fy, fw, fh = largest
        face_center_x = fx + fw // 2

        log.info("Face detected at center x=%d in webcam frame", face_center_x)

        # Crop width: wide enough for good framing (~1.6x webcam output ratio)
        # Target aspect ratio matches output: OUT_W / WEBCAM_H = 1080/672 ≈ 1.607
        crop_w = min(int(SRC_H * OUT_W / WEBCAM_H), SRC_WEBCAM_W)  # ~1732px, capped at 1920
        crop_h = SRC_H

        # Center crop on face, clamped to webcam bounds
        crop_x = max(0, min(face_center_x - crop_w // 2, SRC_WEBCAM_W - crop_w))

        # Translate to full-frame coordinates
        full_crop_x = SRC_WEBCAM_X + crop_x

        log.info("Webcam crop: %dx%d @ (%d,0) [face-centered]", crop_w, crop_h, full_crop_x)
        return (crop_w, crop_h, full_crop_x, 0)

    except Exception as e:
        log.warning("Face detection failed: %s, using fallback", e)
        return (FALLBACK_WEBCAM_CROP_W, FALLBACK_WEBCAM_CROP_H,
                FALLBACK_WEBCAM_CROP_X, FALLBACK_WEBCAM_CROP_Y)


# ---------------------------------------------------------------------------
# Encoder detection
# ---------------------------------------------------------------------------

def _detect_encoder() -> Tuple[str, List[str]]:
    """Auto-detect best encoder. NVENC > QSV > AMF > CPU."""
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
) -> bool:
    """
    Export a single clip as a 9:16 vertical reaction short.

    Enhanced editing (optional):
      - Face zoom: random 1.2x zoompan bursts timed with speech for retention
      - Dynamic captions: Stanimus-style Whisper captions with keyword coloring

    Layout:
      Top 65%  — Pure video content (no UI, no bars, no watermarks)
      Bottom 35% — Creator webcam (face-centered crop, static frame)

    Audio: mic + desktop mixed together.
    Output: 1080x1920
    """
    duration = clip_end - clip_start
    if duration <= 0:
        log.error("Invalid clip duration: %.3f", duration)
        return False

    encoder, enc_args = _detect_encoder()

    # Sample from the middle of the clip for detection
    sample_time = clip_start + duration / 2

    # Auto-detect crop regions
    log.info("Running smart detection for clip [%.1f-%.1f]...", clip_start, clip_end)
    desk_w, desk_h, desk_x, desk_y = _detect_desktop_content(video_path, sample_time)
    cam_w, cam_h, cam_x, cam_y = _detect_face_center(video_path, sample_time)

    # --- Enhanced editing: face zoom + captions ---
    ass_path = None
    words = None

    # Transcribe if either captions or face zoom is enabled (both need words)
    if enable_captions or enable_face_zoom:
        try:
            from .transcriber import transcribe_clip
            words = transcribe_clip(
                video_path, clip_start, clip_end,
                mic_track=mic_track, model_size=whisper_model_size,
            )
            if words:
                log.info("Transcribed %d words for clip [%.1f-%.1f]", len(words), clip_start, clip_end)
            else:
                log.warning("No words transcribed for clip [%.1f-%.1f]", clip_start, clip_end)
        except Exception as e:
            log.warning("Transcription failed: %s", e)
            words = None

    # Face zoom: build zoom schedule → overlay enable expression
    zoom_enable_expr = None
    zoom_factor = 1.2
    if enable_face_zoom:
        try:
            from .webcam_physics import (
                generate_zoom_schedule,
                generate_zoom_schedule_no_speech,
                generate_zoom_enable_expr,
            )
            if words:
                zoom_values = generate_zoom_schedule(
                    words=words,
                    clip_duration=duration,
                    fps=30,
                )
            else:
                # Fallback: random zooms without speech timing
                zoom_values = generate_zoom_schedule_no_speech(
                    clip_duration=duration,
                    fps=30,
                )
            zoom_enable_expr = generate_zoom_enable_expr(zoom_values, fps=30)
            if zoom_enable_expr:
                log.info("Face zoom: enable expr length %d", len(zoom_enable_expr))
            else:
                log.warning("No zoomed frames in schedule, using static")
        except Exception as e:
            log.warning("Face zoom failed, using static: %s", e)
            zoom_enable_expr = None

    # Captions: generate .ASS from transcribed words
    if enable_captions and words:
        try:
            from .subtitle_engine import generate_ass_subtitles, write_ass_file
            ass_content = generate_ass_subtitles(
                words,
                font_name=caption_font_name, font_size=caption_font_size,
            )
            ass_path = write_ass_file(ass_content)
            log.info("Generated %d caption words", len(words))
        except Exception as e:
            log.warning("Caption generation failed, exporting without: %s", e)
            ass_path = None

    # Build the complex filter — always static vstack layout
    # Desktop stream
    filter_complex = (
        f"[0:v]crop={desk_w}:{desk_h}:{desk_x}:{desk_y},"
        f"scale={OUT_W}:{DESKTOP_H}:flags=lanczos,setsar=1:1[desktop];"
    )

    # Webcam stream — with optional overlay-based zoom
    if zoom_enable_expr:
        # Two-stream approach: normal webcam + zoomed webcam, overlay switches
        # Normal webcam: full face crop → scale
        filter_complex += (
            f"[0:v]crop={cam_w}:{cam_h}:{cam_x}:{cam_y},"
            f"scale={OUT_W}:{WEBCAM_H}:flags=lanczos,setsar=1:1[wcam_n];"
        )
        # Zoomed webcam: tighter center crop (1/zoom_factor) → scale to same size
        zw = int(cam_w / zoom_factor)
        zh = int(cam_h / zoom_factor)
        zx = cam_x + (cam_w - zw) // 2
        zy = cam_y + (cam_h - zh) // 2
        filter_complex += (
            f"[0:v]crop={zw}:{zh}:{zx}:{zy},"
            f"scale={OUT_W}:{WEBCAM_H}:flags=lanczos,setsar=1:1[wcam_z];"
        )
        # Overlay zoomed on top of normal when enable expr is active
        filter_complex += (
            f"[wcam_n][wcam_z]overlay=0:0:enable='{zoom_enable_expr}'[webcam];"
        )
        log.info("Face zoom (overlay) active: normal=%dx%d zoomed=%dx%d",
                 cam_w, cam_h, zw, zh)
    else:
        # Static webcam: crop → scale
        filter_complex += (
            f"[0:v]crop={cam_w}:{cam_h}:{cam_x}:{cam_y},"
            f"scale={OUT_W}:{WEBCAM_H}:flags=lanczos,setsar=1:1[webcam];"
        )

    # Stack desktop + webcam
    filter_complex += (
        f"[desktop][webcam]vstack=inputs=2,"
        f"scale={OUT_W}:{OUT_H}:force_original_aspect_ratio=disable,setsar=1:1"
    )

    # Add subtitle burn if we have an .ASS file
    if ass_path:
        # Escape backslashes and colons for FFmpeg on Windows
        safe_ass = ass_path.replace("\\", "/").replace(":", "\\:")
        filter_complex += f",ass='{safe_ass}'"

    filter_complex += "[vout];"

    # Audio mix
    filter_complex += (
        f"[0:a:{mic_track}]volume={mic_volume}[mic];"
        f"[0:a:{desktop_track}]volume={desktop_volume}[desk];"
        f"[mic][desk]amix=inputs=2:duration=shortest[aout]"
    )

    # Ensure output directory exists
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

    log.info("Exporting clip [%.1f-%.1f] → %s (captions=%s, face_zoom=%s)",
             clip_start, clip_end, output_path,
             bool(ass_path), bool(zoom_enable_expr))

    try:
        result = subprocess.run(cmd, capture_output=True, timeout=600)

        if result.returncode != 0:
            stderr = result.stderr.decode(errors="replace")[-1000:]
            log.error("FFmpeg export failed:\n%s", stderr)
            return False

        log.info("Exported: %s (%.1fs)", output_path, duration)
        return True

    except subprocess.TimeoutExpired:
        log.error("Export timed out after 600s")
        return False
    except Exception as e:
        log.error("Export failed: %s", e)
        return False
    finally:
        # Clean up temp .ASS file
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
) -> List[Dict[str, Any]]:
    """
    Export multiple clips from a session.

    Returns list of {clip_id, output_path, success} results.
    """
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    total = len(clips)
    results = []

    _emit_progress(0, f"Exporting 0/{total} clips")

    for i, clip in enumerate(clips):
        clip_id = clip.get("id", f"clip_{i:03d}")
        clip_num = i + 1

        # Generate output filename
        start_str = f"{clip['clip_start']:.0f}s"
        output_name = f"{session_id}_{clip_num:03d}_{start_str}.mp4"
        output_path = os.path.join(output_dir, output_name)

        _emit_progress(
            int((i / total) * 100),
            f"Exporting {clip_num}/{total}: {output_name}",
        )

        success = export_clip(
            video_path=video_path,
            clip_start=clip["clip_start"],
            clip_end=clip["clip_end"],
            output_path=output_path,
            mic_track=mic_track,
            desktop_track=desktop_track,
            mic_volume=mic_volume,
            desktop_volume=desktop_volume,
            enable_captions=enable_captions,
            enable_face_zoom=enable_face_zoom,
            caption_font_size=caption_font_size,
            caption_font_name=caption_font_name,
            whisper_model_size=whisper_model_size,
        )

        results.append({
            "clip_id": clip_id,
            "output_path": output_path if success else None,
            "success": success,
        })

    _emit_progress(100, f"Done — {sum(1 for r in results if r['success'])}/{total} exported")
    return results
