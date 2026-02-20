"""
OpenCV Template Matching Implementation for LRE Shorts Factory
===============================================================

This module provides OpenCV-based template matching for detecting YouTube Shorts
video player regions in reaction recordings.

Functions:
-----------

detect_shorts_player_bounds(video_path, sample_time, template_path)
    Detects YouTube Shorts video player using template matching.
    
    Args:
        video_path: Path to source video file
        sample_time: Timestamp to sample (default: 0.5s)
        template_path: Optional custom template path
    
    Returns:
        Tuple of (x, y, width, height) in full-frame coordinates
    
    Raises:
        FileNotFoundError: If template image not found
        RuntimeError: If template match fails

extract_shorts_with_ffmpeg(video_path, x, y, width, height, output_path, ...)
    Extracts the video player region using FFmpeg with precise cropping.
    
    Filter chain:
        crop={width}:{height}:{x}:{y},
        setsar=1,
        scale=1080:1267:force_original_aspect_ratio=increase,
        crop=1080:1267

Integration:
------------

To use in export_clip(), call before setting desk_x, desk_y, desk_w, desk_h:

    # Detect shorts player bounds
    player_x, player_y, player_w, player_h = detect_shorts_player_bounds(
        video_path=video_path,
        sample_time=clip_start + duration * 0.1,  # Sample at 10% into clip
    )
    
    # Override auto-detected values with template-matched values
    desk_x, desk_y, desk_w, desk_h = player_x, player_y, player_w, player_h

Template Image:
---------------

Place the template image at:
    core/shorts_factory/assets/shorts_ui_template.png

The template should contain the Like/Comment/Share buttons from YouTube Shorts UI,
captured at a consistent resolution. Recommended size: ~60x200 pixels.

Threshold:
----------

TEMPLATE_MATCH_THRESHOLD = 0.8

Matches below this confidence level trigger a warning and fallback to legacy detection.

Aspect Ratio:
-------------

SHORTS_ASPECT_RATIO = 9/16 (0.5625)

Used to calculate player width from height:
    player_width = player_height * 9/16

Example Usage:
--------------

    # Test with a video file
    from compositor import detect_shorts_player_bounds
    
    bounds = detect_shorts_player_bounds(
        video_path="session_73a43b18.mkv",
        sample_time=5.0,
    )
    print(f"Player bounds: {bounds}")
    
    # Extract the player
    from compositor import extract_shorts_with_ffmpeg
    
    extract_shorts_with_ffmpeg(
        video_path="session_73a43b18.mkv",
        x=bounds[0],
        y=bounds[1],
        width=bounds[2],
        height=bounds[3],
        output_path="output.mp4",
        clip_start=0,
        clip_end=10,
    )

Testing:
--------

Run the test script:
    python test_template_matching.py

This creates synthetic test data and verifies:
1. Template matching accuracy
2. FFmpeg extraction with correct output dimensions
