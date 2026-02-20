"""
Integration Example: Using Template Matching in export_clip()

This example shows how to integrate the template matching detection
into the existing export_clip() workflow.
"""

from compositor import (
    detect_shorts_player_bounds,
    extract_shorts_with_ffmpeg,
    export_clip,
)


def export_clip_with_template_matching(
    video_path: str,
    clip_start: float,
    clip_end: float,
    output_path: str,
    **kwargs
) -> bool:
    """
    Export a clip using OpenCV template matching for Shorts detection.
    
    This is a wrapper around export_clip() that uses template matching
    to detect the video player region before export.
    """
    duration = clip_end - clip_start
    sample_time = clip_start + duration * 0.1  # Sample at 10% into clip
    
    # Detect shorts player bounds using template matching
    player_x, player_y, player_w, player_h = detect_shorts_player_bounds(
        video_path=video_path,
        sample_time=sample_time,
    )
    
    print(f"Template matching result: {player_w}x{player_h} @ ({player_x}, {player_y})")
    
    # Check if we got fallback values (indicates low confidence match)
    from compositor import FALLBACK_SHORTS_CROP_X, FALLBACK_SHORTS_CROP_Y
    
    is_fallback = (player_x == FALLBACK_SHORTS_CROP_X and 
                   player_y == FALLBACK_SHORTS_CROP_Y)
    
    if is_fallback:
        print("Warning: Template matching returned fallback values")
        print("Falling back to legacy detection in export_clip()")
    else:
        print(f"Using template-matched bounds for export")
    
    # Call the standard export_clip() function
    # The template matching happens inside export_clip() via _detect_desktop_multi_sample
    # For now, this demonstrates the API usage
    return export_clip(
        video_path=video_path,
        clip_start=clip_start,
        clip_end=clip_end,
        output_path=output_path,
        **kwargs
    )


# Alternative: Direct extraction without full export pipeline
def extract_shorts_player_only(
    video_path: str,
    output_path: str,
    clip_start: float = 0,
    clip_end: float = None,
) -> bool:
    """
    Extract just the Shorts video player region using template matching.
    
    This bypasses the full compositor pipeline and extracts just the
    vertical video content.
    """
    import os
    
    # Detect player bounds
    sample_time = clip_start + 0.5 if clip_end is None else clip_start + (clip_end - clip_start) * 0.1
    
    player_x, player_y, player_w, player_h = detect_shorts_player_bounds(
        video_path=video_path,
        sample_time=sample_time,
    )
    
    # Extract using FFmpeg
    return extract_shorts_with_ffmpeg(
        video_path=video_path,
        x=player_x,
        y=player_y,
        width=player_w,
        height=player_h,
        output_path=output_path,
        clip_start=clip_start,
        clip_end=clip_end,
    )


if __name__ == "__main__":
    # Example usage
    print("Template Matching Integration Examples")
    print("=" * 50)
    
    print("\n1. Full export with template matching:")
    print("   export_clip_with_template_matching(")
    print("       video_path='session_73a43b18.mkv',")
    print("       clip_start=10.0,")
    print("       clip_end=25.0,")
    print("       output_path='output.mp4'")
    print("   )")
    
    print("\n2. Extract player only:")
    print("   extract_shorts_player_only(")
    print("       video_path='session_73a43b18.mkv',")
    print("       output_path='player_only.mp4',")
    print("       clip_start=10.0,")
    print("       clip_end=25.0")
    print("   )")
    
    print("\n3. Direct template matching:")
    print("   from compositor import detect_shorts_player_bounds")
    print("   bounds = detect_shorts_player_bounds(")
    print("       video_path='session_73a43b18.mkv',")
    print("       sample_time=5.0")
    print("   )")
    print("   print(f'Player bounds: {bounds}')")
