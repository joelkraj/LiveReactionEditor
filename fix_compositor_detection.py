"""
Fixed desktop detection function for compositor.py

This will replace the broken _detect_desktop_content() function.
"""

def _detect_desktop_content_FIXED(
    video_path: str,
    sample_time: float,
) -> Tuple[int, int, int, int]:
    """
    NEW FIXED VERSION: Smart desktop crop detection with proper video player isolation.
    
    Strategy:
    1. Platform detection (YouTube, TikTok, etc.)
    2. Find brightest vertical region (video player is MUCH brighter than dark UI panels)
    3. Skip browser UI (top 100px)
    4. Skip dark side panels (Scorecard, sidebar, action rail)
    5. Return tight crop centered on video player ONLY
    
    Returns (crop_w, crop_h, crop_x, crop_y) in full-frame coordinates.
    """
    import cv2
    import numpy as np
    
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
        
        # Step 1: Skip browser UI (top 100px minimum)
        BROWSER_UI_MIN_Y = 100
        safe_gray = gray[BROWSER_UI_MIN_Y:, :]
        safe_h = safe_gray.shape[0]
        
        # Step 2: Find brightest vertical column regions (video player)
        # The video player is MUCH brighter than dark UI panels (Scorecard, sidebar)
        col_brightness = np.mean(safe_gray, axis=0)
        
        # Threshold: video player columns are typically 100-150+ brightness
        # Dark UI panels (Scorecard) are 30-60 brightness
        BRIGHT_THRESHOLD = 80  # Mid-point threshold
        bright_cols = col_brightness > BRIGHT_THRESHOLD
        
        if not np.any(bright_cols):
            log.warning("No bright columns found, using fallback")
            return (FALLBACK_SHORTS_CROP_W, FALLBACK_SHORTS_CROP_H,
                    FALLBACK_SHORTS_CROP_X + SRC_DESKTOP_X, FALLBACK_SHORTS_CROP_Y)
        
        # Find the main bright region (video player)
        # Use connected components to find contiguous bright columns
        # Start of bright region
        first_bright = np.argmax(bright_cols)
        # End of bright region
        last_bright = len(bright_cols) - np.argmax(bright_cols[::-1]) - 1
        
        bright_width = last_bright - first_bright + 1
        bright_center = first_bright + bright_width // 2
        
        log.info("Bright region: x=%d to %d (width=%d, center=%d)", 
                 first_bright, last_bright, bright_width, bright_center)
        
        # Step 3: Platform-specific adjustments
        if platform == "youtube_studio_analytics":
            # YouTube Studio: Scorecard on left (~250-600px), video on right (~650-950px)
            # Force crop to right side where video player is
            # Video player is typically at x=700-900 (center ~800)
            video_center_x = 850  # YouTube Studio video player center
            crop_w = 550  # Reasonable width for portrait video
            
        elif platform in ("youtube_watch", "youtube"):
            # Regular YouTube Shorts: May have Scorecard panel
            # If bright region is suspiciously wide (>800px), it's including the Scorecard
            if bright_width > 800:
                # Find the BRIGHTEST sub-region (the actual video)
                # Sample column brightnesses within the bright region
                bright_region_samples = col_brightness[first_bright:last_bright+1]
                # Find peak brightness location
                peak_offset = np.argmax(bright_region_samples)
                video_center_x = first_bright + peak_offset
                crop_w = min(550, bright_width // 2)  # Use half width or 550px
                log.info("Wide bright region detected, centering on peak brightness x=%d", video_center_x)
            else:
                video_center_x = bright_center
                crop_w = min(bright_width + 100, 650)  # Add padding, cap at 650px
                
        elif platform == "tiktok":
            # TikTok: Usually centered, full-screen portrait
            video_center_x = bright_center
            crop_w = min(bright_width + 50, 600)
            
        else:
            # Generic: center on brightest region
            video_center_x = bright_center
            crop_w = min(bright_width + 100, 650)
        
        # Step 4: Compute crop rectangle
        crop_x = video_center_x - crop_w // 2
        crop_y = BROWSER_UI_MIN_Y
        crop_h = safe_h
        
        # Clamp crop to desktop bounds
        crop_x = max(0, min(crop_x, w - crop_w))
        
        # Step 5: Refine crop using row brightness (trim dark top/bottom if present)
        crop_region = gray[crop_y:crop_y + crop_h, crop_x:crop_x + crop_w]
        row_brightness = np.mean(crop_region, axis=1)
        
        # Find first bright row (skip dark letterbox at top)
        BRIGHT_ROW_THRESH = 60
        bright_rows = row_brightness > BRIGHT_ROW_THRESH
        if np.any(bright_rows):
            first_bright_row = np.argmax(bright_rows)
            last_bright_row = len(bright_rows) - np.argmax(bright_rows[::-1]) - 1
            
            # Update crop_y and crop_h
            crop_y += first_bright_row
            crop_h = last_bright_row - first_bright_row + 1
            
            log.info("Row trim: removed %d px from top, final h=%d", first_bright_row, crop_h)
        
        # Step 6: Enforce target aspect ratio (1080/1248 = 0.865)
        target_aspect = 1080 / 1248
        current_aspect = crop_w / crop_h
        
        if current_aspect > target_aspect:
            # Too wide, trim sides
            new_w = int(crop_h * target_aspect)
            crop_x += (crop_w - new_w) // 2
            crop_w = new_w
            log.info("Aspect correction: trimmed to %dpx width (%.3f -> %.3f)", 
                     crop_w, current_aspect, target_aspect)
        
        # Clamp final crop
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
        log.warning("Desktop detection failed: %s, using fallback", e)
        return (FALLBACK_SHORTS_CROP_W, FALLBACK_SHORTS_CROP_H,
                FALLBACK_SHORTS_CROP_X + SRC_DESKTOP_X, FALLBACK_SHORTS_CROP_Y)


# Helper function for finding longest contiguous True run
def _longest_true_run(arr):
    """Find the start index and length of the longest contiguous True run."""
    best_start, best_len = 0, 0
    curr_start, curr_len = 0, 0
    for i, v in enumerate(arr):
        if v:
            if curr_len == 0:
                curr_start = i
            curr_len += 1
        else:
            if curr_len > best_len:
                best_start, best_len = curr_start, curr_len
            curr_len = 0
    if curr_len > best_len:
        best_start, best_len = curr_start, curr_len
    return best_start, best_len
