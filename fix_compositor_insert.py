"""
NEW FUNCTION TO INSERT INTO compositor.py after _identify_platform()
"""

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
    import cv2
    import numpy as np
    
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
