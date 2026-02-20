"""
Debug script to visualize desktop crop detection.

Usage:
    python debug_desktop_crop.py <video_path> [sample_time]

Outputs annotated images showing each detection step.
"""

import sys
import os
import cv2
import numpy as np
import tempfile
import subprocess
from pathlib import Path

# Constants from compositor (hardcoded to avoid broken imports)
SRC_DESKTOP_X = 1920
SRC_DESKTOP_W = 1920
SRC_H = 1080
BROWSER_UI_MIN_Y = 100
OUTPUT_DIR = Path(__file__).parent / "debug_output"


def draw_rect(img, x, y, w, h, color, label=None, thickness=2):
    """Draw rectangle on image with optional label."""
    cv2.rectangle(img, (x, y), (x + w, y + h), color, thickness)
    if label:
        font = cv2.FONT_HERSHEY_SIMPLEX
        font_scale = 0.6
        font_thickness = 2
        (tw, th), _ = cv2.getTextSize(label, font, font_scale, font_thickness)
        # Background for text
        cv2.rectangle(img, (x, y - th - 8), (x + tw + 6, y), color, -1)
        cv2.putText(img, label, (x + 3, y - 5), font, font_scale, (255, 255, 255), font_thickness)


def detect_platform(gray_frame):
    """Simplified platform detection."""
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
        if mid_left_dark > 0.6 and mid_left_bright_spots > 0.05:
            return "youtube_studio_analytics"
        elif center_variance > 40 and center_bright_ratio > 0.3:
            return "youtube_watch"
    
    # Check for TikTok (very dark sides, bright center video)
    left_quarter = gray_frame[:, :w//4]
    right_quarter = gray_frame[:, 3*w//4:]
    sides_dark = (np.mean(left_quarter) < 40) and (np.mean(right_quarter) < 40)
    center_bright = np.mean(center) > 80
    
    if sides_dark and center_bright and center_variance > 50:
        return "tiktok"
    
    return "unknown"


def analyze_brightness_profile(gray_frame):
    """Analyze row/column brightness to find video content."""
    h, w = gray_frame.shape
    
    # Column profile (horizontal)
    col_means = np.mean(gray_frame, axis=0)
    
    # Row profile (vertical)
    row_means = np.mean(gray_frame, axis=1)
    
    return col_means, row_means


def find_bright_content_bbox(gray_frame, min_brightness=50):
    """Find bounding box of bright content (video player)."""
    h, w = gray_frame.shape
    
    # Threshold to find bright regions
    _, binary = cv2.threshold(gray_frame, min_brightness, 255, cv2.THRESH_BINARY)
    
    # Find contours
    contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    
    if not contours:
        return None
    
    # Find largest contour
    largest = max(contours, key=cv2.contourArea)
    x, y, w, h = cv2.boundingRect(largest)
    
    return (x, y, w, h)


def detect_motion_regions(frames):
    """Detect motion across multiple frames."""
    if len(frames) < 2:
        return None
    
    # Get dimensions from first frame
    h, w = frames[0][1].shape
    motion_accum = np.zeros((h, w), dtype=np.float32)
    
    # Accumulate motion across frame pairs
    for i in range(1, len(frames)):
        _, prev_gray = frames[i - 1]
        _, curr_gray = frames[i]
        
        diff = cv2.absdiff(prev_gray, curr_gray)
        motion_accum += (diff > 15).astype(np.float32)
    
    # Normalize
    motion_frac = motion_accum / (len(frames) - 1)
    
    # Threshold: pixel had motion in at least 30% of frame pairs
    motion_mask = (motion_frac >= 0.3).astype(np.uint8) * 255
    
    return motion_mask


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


def extract_desktop_frames(video_path, center_time, count=3, spacing=0.5):
    """Extract multiple frames from the desktop half for motion analysis."""
    frames = []
    half_span = (count - 1) * spacing / 2
    for i in range(count):
        t = center_time - half_span + i * spacing
        frame, gray = extract_desktop_frame(video_path, max(0.1, t))
        if frame is not None:
            frames.append((frame, gray))
    return frames


def debug_detection(video_path, sample_time=10.0):
    """Run full detection pipeline with debug visualization."""
    OUTPUT_DIR.mkdir(exist_ok=True)
    
    print(f"\n{'='*60}")
    print(f"DEBUG: Desktop Crop Detection")
    print(f"Video: {video_path}")
    print(f"Sample time: {sample_time}s")
    print(f"{'='*60}\n")
    
    # Step 1: Extract frame
    print("Step 1: Extracting desktop frame...")
    frame, gray = extract_desktop_frame(video_path, sample_time)
    
    if frame is None:
        print("❌ Failed to extract frame")
        return
    
    h, w = gray.shape
    print(f"✓ Frame extracted: {w}x{h}")
    
    # Save original
    cv2.imwrite(str(OUTPUT_DIR / "1_original.png"), frame)
    
    # Step 2: Platform detection
    print("\nStep 2: Platform detection...")
    platform = detect_platform(gray)
    print(f"✓ Platform: {platform}")
    
    # Visualize platform detection zones
    vis_platform = frame.copy()
    # Left sidebar zone
    cv2.rectangle(vis_platform, (0, 0), (200, h), (255, 0, 0), 2)
    cv2.putText(vis_platform, "Left sidebar", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 0, 0), 2)
    # Mid-left analytics zone
    cv2.rectangle(vis_platform, (250, 0), (650, h), (0, 255, 0), 2)
    cv2.putText(vis_platform, "Analytics zone", (260, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
    # Center video zone
    cv2.rectangle(vis_platform, (600, 0), (1200, h), (0, 0, 255), 2)
    cv2.putText(vis_platform, "Center video", (610, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)
    cv2.imwrite(str(OUTPUT_DIR / "2_platform_zones.png"), vis_platform)
    
    # Step 3: Browser UI exclusion zone
    print("\nStep 3: Browser UI exclusion zone...")
    vis_browser_ui = frame.copy()
    cv2.rectangle(vis_browser_ui, (0, 0), (w, BROWSER_UI_MIN_Y), (0, 0, 255), -1)
    cv2.addWeighted(vis_browser_ui, 0.3, frame, 0.7, 0, vis_browser_ui)
    draw_rect(vis_browser_ui, 0, BROWSER_UI_MIN_Y, w, 5, (0, 255, 0), "Safe crop starts here", 3)
    cv2.imwrite(str(OUTPUT_DIR / "3_browser_ui_zone.png"), vis_browser_ui)
    print(f"✓ Browser UI zone: 0-{BROWSER_UI_MIN_Y}px (excluded)")
    
    # Step 4: Brightness analysis
    print("\nStep 4: Brightness analysis...")
    col_means, row_means = analyze_brightness_profile(gray)
    
    # Find bright columns (likely video content)
    bright_col_threshold = 50
    bright_cols = col_means > bright_col_threshold
    
    if np.any(bright_cols):
        bright_x_start = np.argmax(bright_cols)
        bright_x_end = len(bright_cols) - np.argmax(bright_cols[::-1])
        bright_width = bright_x_end - bright_x_start
        print(f"✓ Bright columns: x={bright_x_start} to {bright_x_end} (width={bright_width})")
    else:
        bright_x_start, bright_x_end = 0, w
        print("⚠ No distinct bright columns found")
    
    # Find bright rows (excluding browser UI)
    bright_rows = row_means[BROWSER_UI_MIN_Y:] > bright_col_threshold
    if np.any(bright_rows):
        bright_y_start = BROWSER_UI_MIN_Y + np.argmax(bright_rows)
        bright_y_end = BROWSER_UI_MIN_Y + (len(bright_rows) - np.argmax(bright_rows[::-1]))
        bright_height = bright_y_end - bright_y_start
        print(f"✓ Bright rows: y={bright_y_start} to {bright_y_end} (height={bright_height})")
    else:
        bright_y_start, bright_y_end = BROWSER_UI_MIN_Y, h
        print("⚠ No distinct bright rows found")
    
    # Visualize brightness
    vis_brightness = frame.copy()
    if bright_x_end > bright_x_start and bright_y_end > bright_y_start:
        draw_rect(vis_brightness, bright_x_start, bright_y_start, 
                 bright_x_end - bright_x_start, bright_y_end - bright_y_start,
                 (0, 255, 255), "Bright content", 2)
    cv2.imwrite(str(OUTPUT_DIR / "4_brightness_bbox.png"), vis_brightness)
    
    # Step 5: Motion detection
    print("\nStep 5: Motion detection (multi-frame)...")
    frames = extract_desktop_frames(video_path, sample_time, count=5, spacing=0.3)
    print(f"✓ Extracted {len(frames)} frames")
    
    if len(frames) >= 2:
        motion_mask = detect_motion_regions(frames)
        
        # Find motion bbox
        coords = cv2.findNonZero(motion_mask)
        if coords is not None:
            mx, my, mw, mh = cv2.boundingRect(coords)
            motion_ratio = np.sum(motion_mask > 0) / (h * w)
            print(f"✓ Motion bbox: {mw}x{mh} @ ({mx},{my}), motion={motion_ratio*100:.1f}%")
            
            # Visualize motion
            vis_motion = frame.copy()
            # Overlay motion mask in green
            motion_overlay = cv2.cvtColor(motion_mask, cv2.COLOR_GRAY2BGR)
            motion_overlay[:, :, 1] = motion_mask  # Green channel
            cv2.addWeighted(vis_motion, 0.7, motion_overlay, 0.3, 0, vis_motion)
            draw_rect(vis_motion, mx, my, mw, mh, (0, 255, 0), f"Motion bbox ({motion_ratio*100:.1f}%)", 3)
            cv2.imwrite(str(OUTPUT_DIR / "5_motion_detection.png"), vis_motion)
        else:
            print("⚠ No motion detected")
            mx, my, mw, mh = 0, 0, w, h
    else:
        print("⚠ Not enough frames for motion detection")
        mx, my, mw, mh = 0, 0, w, h
    
    # Step 6: Combined detection
    print("\nStep 6: Combined analysis...")
    vis_combined = frame.copy()
    
    # Draw all detected regions
    if bright_x_end > bright_x_start:
        draw_rect(vis_combined, bright_x_start, bright_y_start, 
                 bright_x_end - bright_x_start, bright_y_end - bright_y_start,
                 (0, 255, 255), "Brightness", 2)
    
    if mw > 0 and mh > 0:
        draw_rect(vis_combined, mx, my, mw, mh, (0, 255, 0), "Motion", 2)
    
    # Browser UI zone
    cv2.rectangle(vis_combined, (0, 0), (w, BROWSER_UI_MIN_Y), (0, 0, 255), 3)
    cv2.putText(vis_combined, "BROWSER UI (EXCLUDE)", (10, 50), 
               cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)
    
    cv2.imwrite(str(OUTPUT_DIR / "6_combined.png"), vis_combined)
    
    # Step 7: Proposed crop
    print("\nStep 7: Computing proposed crop...")
    
    # Intersect brightness and motion bboxes
    if mw > 0 and bright_x_end > bright_x_start:
        crop_x = max(mx, bright_x_start)
        crop_y = max(my, bright_y_start, BROWSER_UI_MIN_Y)
        crop_x_end = min(mx + mw, bright_x_end)
        crop_y_end = min(my + mh, bright_y_end)
        
        crop_w = crop_x_end - crop_x
        crop_h = crop_y_end - crop_y
    else:
        # Fallback: use center crop below browser UI
        crop_w = 600
        crop_h = h - BROWSER_UI_MIN_Y
        crop_x = (w - crop_w) // 2
        crop_y = BROWSER_UI_MIN_Y
    
    # Clamp to valid range
    crop_w = max(200, min(crop_w, w))
    crop_h = max(400, min(crop_h, h - crop_y))
    
    # Ensure aspect ratio matches output target (1080/1248 = 0.865)
    target_aspect = 1080 / 1248
    current_aspect = crop_w / crop_h
    
    if current_aspect > target_aspect:
        # Too wide, trim sides
        new_w = int(crop_h * target_aspect)
        crop_x += (crop_w - new_w) // 2
        crop_w = new_w
        print(f"  Aspect correction: trimmed width to {crop_w} (aspect {current_aspect:.3f} → {target_aspect:.3f})")
    
    # Clamp final crop
    crop_x = max(0, min(crop_x, w - crop_w))
    crop_y = max(BROWSER_UI_MIN_Y, min(crop_y, h - crop_h))
    
    print(f"✓ Proposed crop: {crop_w}x{crop_h} @ ({crop_x},{crop_y})")
    print(f"  Aspect ratio: {crop_w/crop_h:.3f} (target: {target_aspect:.3f})")
    print(f"  Full-frame coords: ({crop_x + SRC_DESKTOP_X},{crop_y})")
    
    # Visualize final crop
    vis_final = frame.copy()
    draw_rect(vis_final, crop_x, crop_y, crop_w, crop_h, 
             (255, 0, 255), f"FINAL CROP {crop_w}x{crop_h}", 4)
    cv2.rectangle(vis_final, (0, 0), (w, BROWSER_UI_MIN_Y), (0, 0, 255), 2)
    cv2.imwrite(str(OUTPUT_DIR / "7_final_crop.png"), vis_final)
    
    # Save cropped result
    cropped = frame[crop_y:crop_y+crop_h, crop_x:crop_x+crop_w]
    cv2.imwrite(str(OUTPUT_DIR / "8_cropped_result.png"), cropped)
    
    print(f"\n{'='*60}")
    print(f"✓ Debug images saved to: {OUTPUT_DIR}")
    print(f"{'='*60}\n")
    
    return {
        "platform": platform,
        "crop": (crop_x, crop_y, crop_w, crop_h),
        "full_frame_crop": (crop_x + SRC_DESKTOP_X, crop_y, crop_w, crop_h),
    }


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python debug_desktop_crop.py <video_path> [sample_time]")
        print("\nExample:")
        print("  python debug_desktop_crop.py test_video.mp4 10.0")
        sys.exit(1)
    
    video_path = sys.argv[1]
    sample_time = float(sys.argv[2]) if len(sys.argv) > 2 else 10.0
    
    if not os.path.exists(video_path):
        print(f"❌ Video not found: {video_path}")
        sys.exit(1)
    
    result = debug_detection(video_path, sample_time)
    
    if result:
        print("\nResult:")
        print(f"  Platform: {result['platform']}")
        print(f"  Desktop crop: {result['crop']}")
        print(f"  Full-frame crop: {result['full_frame_crop']}")
