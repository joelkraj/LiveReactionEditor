"""
Test script for OpenCV Template Matching in LRE Shorts Factory.

This script:
1. Creates a sample shorts_ui_template.png (Like/Comment/Share buttons)
2. Creates a mock video frame with Shorts UI layout
3. Tests the detect_shorts_player_bounds() function
4. Runs FFmpeg extraction test

Usage:
    python test_template_matching.py
"""

import cv2
import numpy as np
import subprocess
import tempfile
import os
from pathlib import Path
from typing import Tuple

# Add parent directory to path for imports
import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from compositor import (
    detect_shorts_player_bounds,
    extract_shorts_with_ffmpeg,
    TEMPLATE_MATCH_THRESHOLD,
    SHORTS_ASPECT_RATIO,
)


def create_sample_template(output_path: str, size: Tuple[int, int] = (60, 200)):
    """Create a sample template image for Like/Comment/Share buttons."""
    w, h = size
    
    # Create white background
    template = np.ones((h, w, 3), dtype=np.uint8) * 255
    
    # Draw Like button (heart shape approximation)
    cv2.circle(template, (w//2, 30), 15, (255, 0, 0), -1)  # Blue circle
    cv2.circle(template, (w//2 - 10, 30), 10, (255, 0, 0), -1)
    cv2.circle(template, (w//2 + 10, 30), 10, (255, 0, 0), -1)
    
    # Draw Comment button (speech bubble)
    cv2.ellipse(template, (w//2, 80), (20, 15), 0, 0, 360, (100, 100, 100), -1)
    cv2.circle(template, (w//2 - 5, 80), 3, (255, 255, 255), -1)
    cv2.circle(template, (w//2 + 5, 80), 3, (255, 255, 255), -1)
    
    # Draw Share button (arrow)
    pts = np.array([[w//2, 130], [w//2 - 15, 150], [w//2 + 15, 150]], dtype=np.int32)
    cv2.fillPoly(template, [pts], (0, 200, 0))
    cv2.rectangle(template, (w//2 - 5, 140), (w//2 + 5, 170), (0, 200, 0), -1)
    
    # Add some noise/grain for realism
    noise = np.random.normal(0, 5, template.shape).astype(np.int16)
    template = np.clip(template.astype(np.int16) + noise, 0, 255).astype(np.uint8)
    
    cv2.imwrite(output_path, template)
    print(f"Created sample template: {output_path} ({w}x{h})")
    return output_path


def create_mock_shorts_frame(
    output_path: str,
    frame_size: Tuple[int, int] = (1920, 1080),
    player_size: Tuple[int, int] = (608, 1080),
) -> Tuple[int, int, int, int]:
    """
    Create a mock YouTube Shorts frame for testing.
    
    Returns:
        (player_x, player_y, player_w, player_h) - Ground truth bounds
    """
    frame_w, frame_h = frame_size
    player_w, player_h = player_size
    
    # Create frame with dark background (typical YouTube dark mode)
    frame = np.ones((frame_h, frame_w, 3), dtype=np.uint8) * 20
    
    # Position player in center-left area (typical Shorts layout)
    player_x = (frame_w - player_w) // 2 - 100
    player_y = 0
    
    # Draw video content area (simulated video with gradient)
    for y in range(player_y, player_y + player_h):
        for x in range(player_x, player_x + player_w):
            # Create gradient pattern simulating video
            intensity = int(128 + 127 * np.sin(x / 50) * np.cos(y / 50))
            frame[y, x] = [intensity, intensity // 2, intensity // 3]
    
    # Draw UI buttons on the right side of the player
    button_x = player_x + player_w + 50
    button_y = frame_h // 2 - 100
    
    # Draw Like button
    cv2.circle(frame, (button_x + 30, button_y + 30), 20, (255, 255, 255), 3)
    
    # Draw Comment button
    cv2.ellipse(frame, (button_x + 30, button_y + 100), (25, 20), 0, 0, 360, (255, 255, 255), 3)
    
    # Draw Share button
    pts = np.array([
        [button_x + 30, button_y + 150],
        [button_x + 10, button_y + 180],
        [button_x + 50, button_y + 180]
    ], dtype=np.int32)
    cv2.polylines(frame, [pts], True, (255, 255, 255), 3)
    
    # Add sidebar on far right (YouTube sidebar)
    cv2.rectangle(frame, (frame_w - 200, 0), (frame_w, frame_h), (30, 30, 30), -1)
    
    cv2.imwrite(output_path, frame)
    print(f"Created mock frame: {output_path} ({frame_w}x{frame_h})")
    print(f"Ground truth player bounds: ({player_x}, {player_y}, {player_w}, {player_h})")
    
    return (player_x, player_y, player_w, player_h)


def create_test_video(frame_path: str, output_path: str, duration: float = 2.0):
    """Create a short test video from a frame."""
    cmd = [
        "ffmpeg", "-y",
        "-loop", "1",
        "-i", frame_path,
        "-c:v", "libx264",
        "-t", str(duration),
        "-pix_fmt", "yuv420p",
        "-r", "30",
        output_path,
    ]
    result = subprocess.run(cmd, capture_output=True)
    if result.returncode != 0:
        print(f"Failed to create test video: {result.stderr.decode()}")
        return None
    print(f"Created test video: {output_path}")
    return output_path


def test_template_matching():
    """Test the template matching implementation."""
    print("\n" + "="*60)
    print("TESTING: OpenCV Template Matching for Shorts Detection")
    print("="*60)
    
    # Create temporary directory
    with tempfile.TemporaryDirectory() as tmpdir:
        # Use the generated template from assets folder
        assets_dir = Path(__file__).parent / "assets"
        template_path = assets_dir / "shorts_ui_template.png"
        
        if not template_path.exists():
            print(f"Template not found at {template_path}, creating sample...")
            template_path = Path(tmpdir) / "shorts_ui_template.png"
            create_sample_template(str(template_path))
        else:
            print(f"Using existing template: {template_path}")
        
        # Create mock frame
        frame_path = os.path.join(tmpdir, "mock_shorts_frame.png")
        expected_bounds = create_mock_shorts_frame(frame_path)
        
        # Create test video
        video_path = os.path.join(tmpdir, "test_shorts.mp4")
        create_test_video(frame_path, video_path)
        
        # Test detection
        print("\n--- Testing detect_shorts_player_bounds() ---")
        try:
            detected_bounds = detect_shorts_player_bounds(
                video_path=video_path,
                sample_time=0.5,
                template_path=template_path,
            )
            
            print(f"\nExpected bounds: {expected_bounds}")
            print(f"Detected bounds: {detected_bounds}")
            
            # Calculate error
            ex, ey, ew, eh = expected_bounds
            dx, dy, dw, dh = detected_bounds
            
            x_error = abs(dx - ex)
            y_error = abs(dy - ey)
            w_error = abs(dw - ew)
            h_error = abs(dh - eh)
            
            print(f"\nErrors - x: {x_error}px, y: {y_error}px, w: {w_error}px, h: {h_error}px")
            
            # Check if within acceptable tolerance
            tolerance = 50  # pixels
            if x_error <= tolerance and y_error <= tolerance and w_error <= tolerance and h_error <= tolerance:
                print("[PASS] Template matching test PASSED!")
            else:
                print("[FAIL] Template matching test FAILED (errors exceed tolerance)")
                
        except Exception as e:
            print(f"[FAIL] Template matching test FAILED with exception: {e}")
            import traceback
            traceback.print_exc()
        
        # Test FFmpeg extraction
        print("\n--- Testing extract_shorts_with_ffmpeg() ---")
        try:
            output_path = os.path.join(tmpdir, "output_short.mp4")
            success = extract_shorts_with_ffmpeg(
                video_path=video_path,
                x=expected_bounds[0],
                y=expected_bounds[1],
                width=expected_bounds[2],
                height=expected_bounds[3],
                output_path=output_path,
                clip_start=0,
                clip_end=1.0,
            )
            
            if success and os.path.exists(output_path):
                print(f"[PASS] FFmpeg extraction test PASSED!")
                print(f"  Output: {output_path}")
                
                # Verify output dimensions
                cap = cv2.VideoCapture(output_path)
                if cap.isOpened():
                    out_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                    out_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                    cap.release()
                    print(f"  Output dimensions: {out_w}x{out_h}")
                    if abs(out_w - 1080) <= 2 and abs(out_h - 1267) <= 2:
                        print("  [PASS] Output dimensions correct (~1080x1267)")
                    else:
                        print(f"  [FAIL] Output dimensions incorrect (expected ~1080x1267)")
            else:
                print("[FAIL] FFmpeg extraction test FAILED")
                
        except Exception as e:
            print(f"[FAIL] FFmpeg extraction test FAILED with exception: {e}")
            import traceback
            traceback.print_exc()
    
    print("\n" + "="*60)
    print("TEST COMPLETE")
    print("="*60)


if __name__ == "__main__":
    test_template_matching()
