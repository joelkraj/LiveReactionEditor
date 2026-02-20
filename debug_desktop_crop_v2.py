"""
Debug script v2 with FIXED detection logic
"""

import sys
import os
import cv2
import numpy as np
import tempfile
import subprocess
from pathlib import Path

# Constants
SRC_DESKTOP_X = 1920
SRC_DESKTOP_W = 1920
SRC_H = 1080
BROWSER_UI_MIN_Y = 100
OUTPUT_DIR = Path(__file__).parent / "debug_output_v2"

FALLBACK_SHORTS_CROP_W = 600
FALLBACK_SHORTS_CROP_H = SRC_H
FALLBACK_SHORTS_CROP_X = (SRC_DESKTOP_W - FALLBACK_SHORTS_CROP_W) // 2
FALLBACK_SHORTS_CROP_Y = 0


def extract_desktop_frame(video_path, sample_time):
    """Extract a single frame of the desktop half."""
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


def identify_platform(gray_frame):
    """Platform detection."""
    h, w = gray_frame.shape
    
    left_200 = gray_frame[:, :200]
    left_dark_ratio = np.sum(left_200 < 60) / left_200.size
    left_has_icons = np.std(left_200) > 25
    
    mid_left = gray_frame[:, 250:650]
    mid_left_dark = np.sum(mid_left < 50) / mid_left.size
    mid_left_bright_spots = np.sum(mid_left > 200) / mid_left.size
    
    center = gray_frame[:, 600:1200]
    center_variance = np.std(center)
    center_bright_ratio = np.sum(center > 100) / center.size
    
    if left_dark_ratio > 0.7 and left_has_icons:
        if mid_left_dark > 0.6 and mid_left_bright_spots > 0.05:
            return "youtube_studio_analytics"
        elif center_variance > 40 and center_bright_ratio > 0.3:
            return "youtube_watch"
    
    left_quarter = gray_frame[:, :w//4]
    right_quarter = gray_frame[:, 3*w//4:]
    sides_dark = (np.mean(left_quarter) < 40) and (np.mean(right_quarter) < 40)
    center_bright = np.mean(center) > 80
    
    if sides_dark and center_bright and center_variance > 50:
        return "tiktok"
    
    return "unknown"


def detect_desktop_crop_fixed(frame, gray):
    """FIXED desktop crop detection."""
    h, w = gray.shape
    
    # Platform detection
    platform = identify_platform(gray)
    print(f"  Platform: {platform}")
    
    # Skip browser UI
    safe_gray = gray[BROWSER_UI_MIN_Y:, :]
    safe_h = safe_gray.shape[0]
    
    # Find bright columns (video player)
    col_brightness = np.mean(safe_gray, axis=0)
    
    # NEW APPROACH: Find peak brightness, then expand until sharp drop
    # This handles videos with variable brightness (dark clothing, bright faces)
    
    # Step 1: Find the peak brightness location (center of video)
    peak_idx = np.argmax(col_brightness)
    peak_brightness = col_brightness[peak_idx]
    
    print(f"  Peak brightness: {peak_brightness:.1f} @ x={peak_idx}")
    
    # Step 2: Expand left from peak until sharp drop or very dark region
    # Sharp drop = brightness drops by >50 points (less sensitive to internal shadows)
    # Very dark = brightness < 35 (UI panel territory)
    MIN_BRIGHTNESS = 35  # UI panels are typically <40
    SHARP_DROP_THRESHOLD = 50  # Increased from 40 to be less sensitive to clothing/shadows
    
    video_left = peak_idx
    prev_avg = peak_brightness
    
    for i in range(peak_idx - 1, max(0, peak_idx - 400), -1):
        current_val = col_brightness[i]
        
        # Check for very dark region (UI panel)
        if current_val < MIN_BRIGHTNESS:
            video_left = i + 1
            break
        
        # Check for sharp drop (moving average to smooth noise)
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
    
    print(f"  Expanded video region: x={video_left} to {video_right} (w={video_width})")
    
    # Step 4: Sanity check - video should be 250-700px wide (portrait videos)
    if video_width < 250:
        print(f"  WARNING: Detected width {video_width} too narrow, expanding")
        # Expand to minimum width centered on peak
        target_width = 350
        video_left = max(0, peak_idx - target_width // 2)
        video_right = min(w - 1, video_left + target_width - 1)
        video_width = video_right - video_left + 1
        video_center = (video_left + video_right) // 2
        print(f"  Expanded region: x={video_left} to {video_right} (w={video_width})")
    elif video_width > 700:
        print(f"  WARNING: Detected width {video_width} too wide, using fallback")
        # Fallback: center crop at peak location
        video_width = 450
        video_left = peak_idx - 225
        video_right = peak_idx + 225
        video_center = peak_idx
        print(f"  Fallback region: x={video_left} to {video_right} (w={video_width})")
    
    video_start = video_left
    video_end = video_right
    
    # Step 5: Smart edge trimming - remove ONLY very dark UI panels
    # Be conservative: only trim pixels that are CLEARLY not video content
    if video_width > 250:
        region_brightness = col_brightness[video_left:video_right+1]
        
        # Trim from left: Only remove VERY dark columns (Scorecard ~20-35)
        # Don't trim video shadows (50-70)
        LEFT_EDGE_THRESHOLD = 45  # Scorecard is below this, video is above
        left_trim = 0
        for i in range(min(120, video_width // 3)):
            if region_brightness[i] < LEFT_EDGE_THRESHOLD:
                left_trim = i + 1
            else:
                break
        
        # Trim from right: action rail background (also very dark ~30-45)
        RIGHT_EDGE_THRESHOLD = 45
        right_trim = 0
        for i in range(min(80, video_width // 3)):
            if region_brightness[-(i+1)] < RIGHT_EDGE_THRESHOLD:
                right_trim = i + 1
            else:
                break
        
        if left_trim > 0 or right_trim > 0:
            print(f"  Dark edge trim: left={left_trim}px, right={right_trim}px (threshold=45)")
            video_left += left_trim
            video_width -= (left_trim + right_trim)
            video_right = video_left + video_width - 1
            video_start = video_left
            video_end = video_right
            video_center = (video_left + video_right) // 2
            print(f"  After trim: x={video_left} to {video_right} (w={video_width})")
        
        # Add safety margin on left to ensure NO Scorecard pixels
        LEFT_SAFETY_MARGIN = 10  # Push 10px right from detected edge
        if video_width > 200:
            video_left += LEFT_SAFETY_MARGIN
            video_width -= LEFT_SAFETY_MARGIN
            video_start = video_left
            video_center = (video_left + video_right) // 2
            print(f"  Safety margin: +{LEFT_SAFETY_MARGIN}px from left → x={video_left} (w={video_width})")
    
    # Platform-specific logic
    # Use the detected video region with minimal padding
    
    if platform == "youtube_studio_analytics":
        # YouTube Studio: video player is narrower
        video_center_x = video_center
        crop_w = min(video_width + 60, 550)
        print(f"  YouTube Studio: center={video_center_x}, w={crop_w}")
    elif platform in ("youtube_watch", "youtube"):
        # Regular YouTube: add small padding
        video_center_x = video_center
        crop_w = min(video_width + 80, 600)
        print(f"  YouTube: detected_w={video_width}, crop_w={crop_w}")
    elif platform == "tiktok":
        video_center_x = video_center
        crop_w = min(video_width + 50, 600)
        print(f"  TikTok: center={video_center_x}, w={crop_w}")
    else:
        video_center_x = video_center
        crop_w = min(video_width + 80, 650)
        print(f"  Generic: center={video_center_x}, w={crop_w}")
    
    # Compute crop
    crop_x = video_center_x - crop_w // 2
    crop_y = BROWSER_UI_MIN_Y
    crop_h = safe_h
    
    crop_x = max(0, min(crop_x, w - crop_w))
    
    # Row brightness refinement
    crop_region = gray[crop_y:crop_y + crop_h, crop_x:crop_x + crop_w]
    row_brightness = np.mean(crop_region, axis=1)
    
    BRIGHT_ROW_THRESH = 60
    bright_rows = row_brightness > BRIGHT_ROW_THRESH
    if np.any(bright_rows):
        first_bright_row = np.argmax(bright_rows)
        last_bright_row = len(bright_rows) - np.argmax(bright_rows[::-1]) - 1
        
        crop_y += first_bright_row
        crop_h = last_bright_row - first_bright_row + 1
        print(f"  Row trim: removed {first_bright_row}px from top")
    
    # Aspect ratio enforcement
    target_aspect = 1080 / 1248
    current_aspect = crop_w / crop_h
    
    if current_aspect > target_aspect:
        new_w = int(crop_h * target_aspect)
        crop_x += (crop_w - new_w) // 2
        crop_w = new_w
        print(f"  Aspect correction: {current_aspect:.3f} -> {target_aspect:.3f} (w={crop_w})")
    
    # Final clamp
    crop_x = max(0, min(crop_x, w - crop_w))
    crop_y = max(0, min(crop_y, h - crop_h))
    crop_w = min(crop_w, w - crop_x)
    crop_h = min(crop_h, h - crop_y)
    
    return (crop_x, crop_y, crop_w, crop_h)


def draw_rect(img, x, y, w, h, color, label=None, thickness=2):
    """Draw rectangle with label."""
    cv2.rectangle(img, (x, y), (x + w, y + h), color, thickness)
    if label:
        font = cv2.FONT_HERSHEY_SIMPLEX
        (tw, th), _ = cv2.getTextSize(label, font, 0.6, 2)
        cv2.rectangle(img, (x, y - th - 8), (x + tw + 6, y), color, -1)
        cv2.putText(img, label, (x + 3, y - 5), font, 0.6, (255, 255, 255), 2)


def debug_detection_v2(video_path, sample_time=10.0):
    """Run FIXED detection with visualization."""
    OUTPUT_DIR.mkdir(exist_ok=True)
    
    print(f"\n{'='*70}")
    print(f"DEBUG V2: FIXED Desktop Crop Detection")
    print(f"Video: {video_path}")
    print(f"Sample: {sample_time}s")
    print(f"{'='*70}\n")
    
    # Extract frame
    print("Extracting frame...")
    frame, gray = extract_desktop_frame(video_path, sample_time)
    
    if frame is None:
        print("ERROR: Failed to extract frame")
        return
    
    h, w = gray.shape
    print(f"Frame: {w}x{h}\n")
    
    # Save original
    cv2.imwrite(str(OUTPUT_DIR / "1_original.png"), frame)
    
    # Run fixed detection
    print("Running FIXED detection...")
    result = detect_desktop_crop_fixed(frame, gray)
    
    if result is None:
        print("ERROR: Detection failed")
        return
    
    crop_x, crop_y, crop_w, crop_h = result
    print(f"\nFINAL CROP: {crop_w}x{crop_h} @ ({crop_x},{crop_y})")
    print(f"Full-frame: ({crop_x + SRC_DESKTOP_X},{crop_y})")
    
    # Visualize
    vis = frame.copy()
    
    # Browser UI zone
    cv2.rectangle(vis, (0, 0), (w, BROWSER_UI_MIN_Y), (0, 0, 255), 3)
    cv2.putText(vis, "BROWSER UI (EXCLUDED)", (10, 50), 
               cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)
    
    # Final crop
    draw_rect(vis, crop_x, crop_y, crop_w, crop_h, 
             (0, 255, 0), f"FIXED CROP {crop_w}x{crop_h}", 4)
    
    cv2.imwrite(str(OUTPUT_DIR / "2_fixed_crop.png"), vis)
    
    # Save cropped result
    cropped = frame[crop_y:crop_y+crop_h, crop_x:crop_x+crop_w]
    cv2.imwrite(str(OUTPUT_DIR / "3_cropped_result.png"), cropped)
    
    # Brightness heatmap
    heatmap = cv2.applyColorMap(gray, cv2.COLORMAP_JET)
    draw_rect(heatmap, crop_x, crop_y, crop_w, crop_h, 
             (255, 255, 255), "Crop", 3)
    cv2.imwrite(str(OUTPUT_DIR / "4_brightness_heatmap.png"), heatmap)
    
    print(f"\n{'='*70}")
    print(f"Debug images saved to: {OUTPUT_DIR}")
    print(f"{'='*70}\n")
    
    return result


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python debug_desktop_crop_v2.py <video_path> [sample_time]")
        sys.exit(1)
    
    video_path = sys.argv[1]
    sample_time = float(sys.argv[2]) if len(sys.argv) > 2 else 10.0
    
    if not os.path.exists(video_path):
        print(f"ERROR: Video not found: {video_path}")
        sys.exit(1)
    
    debug_detection_v2(video_path, sample_time)
