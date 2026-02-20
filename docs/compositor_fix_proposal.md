# Compositor Desktop Crop Fix Proposal

## Date: 2025-02-18
## Status: Architecture Review Complete

---

## Executive Summary

Three distinct bugs cause the four user-reported issues. The answer is **C (both) + a fallback fix**:

| Issue | Root Cause | Fix |
|-------|-----------|-----|
| Clips 2,4: Browser chrome visible | Detection falls back → `FALLBACK_SHORTS_CROP_Y=0` includes chrome | **Fix A**: Fallback must skip browser UI |
| Clips 2,4: Browser chrome visible | Detection fails because avg brightness < 40 on dark YouTube Shorts | **Fix B**: Better detection for dark content |
| Clip 3: Too zoomed, caption cut | 9:16 portrait video fills entire desktop section with no margins | **Fix C**: Aspect-aware scaling with padding |

---

## Detailed Analysis

### Frame Measurements (from 1080×1920 output)

#### Clips 2 & 4 — Browser Chrome Problem

**What we see in the output** (1080×1920, desktop = top 1248px):
```
y=0-6:     Dark background (mean ~23) — browser title bar area  
y=7-18:    Tab text starts appearing (mean 36-48, std 20+)  
y=19-28:   TAB BAR PEAK (mean 50-87, var 2900-5700) ← CLEARLY VISIBLE TABS  
y=29-50:   Dark stripe below tabs (mean 18-26)  
y=51-54:   Search bar icons (mean 24-36)  
y=55-95:   YouTube dark background (mean 32-44, flat) — search bar area  
y=96-100:  Nav separator (mean 38-58)  
y=100-155: Dark transition (mean 9-37)  
y=155-175: Last UI elements (mean 15-37)  
y=175+:    Pure black (mean 0) — letterbox above video  
y=385+:    Actual video content begins (mean 80+, var 900+)  
y=850+:    Video content ends → black letterbox below  
```

**Root cause**: The source crop uses `FALLBACK_SHORTS_CROP_Y = 0`, which captures from the very top of the 1920×1080 desktop half — including all browser chrome. The scale mapping is:
- Source y=0–25 (tab bar) → Output y=0–29 ← **visible in output!**
- Source y=50–90 (search bar) → Output y=58–104 ← **visible in output!**

**Why fallback is triggered**: The detection algorithm looks for bright video content in the safe zone (x=780–1284). For YouTube Shorts playback, the actual video rectangle is small (~500×700px), surrounded by massive black regions. The detected region's average brightness falls below the `avg_brightness < 40` threshold, triggering the fallback path.

#### Clip 3 — Zoomed In / Caption Cut

**What we see in the output** (desktop section):
```
y=0-5:     Caption text immediately visible (mean 188-231!) — "protect him at all cost" + emojis  
y=5-85:    Caption area with white/bright text (mean 150-230)  
y=85-170:  Transition zone (mean 46-70)  
y=170-1247: Video content fills ENTIRE remaining area (mean 46-118)  
```

**Root cause**: This is a **9:16 portrait video** (TikTok-style) being watched in the YouTube player. The source content already fills the viewport almost completely. The detection system correctly finds the video bounds but:
1. The video is wider than expected (iPad aspect or wider than strict 9:16)
2. Content fills the entire 1248px desktop section edge-to-edge
3. The caption overlay at the top of the *source video* is at the very top pixel of the cropped region — no breathing room
4. The user says it's "too zoomed in" — the content is being stretched to fill

**Clip 1 — Accepted (reference)**:
```
Content occupies y=131 to y=974 (843px of 1248px = 67.5% fill)
Black bars above (131px) and below (274px) = letterboxed but correct
User says: "Fine — aggressive letterboxing is expected, stretching would make it unviewable"
```

This is a very narrow portrait video (tall 9:16) with correct letterboxing. The black bars are appropriate.

---

## Proposed Architecture Changes

### Fix 1: Fallback Must Skip Browser Chrome (CRITICAL)

The simplest and highest-impact fix. The fallback crop starts at y=0 which always includes browser chrome.

```python
# BEFORE (broken):
FALLBACK_SHORTS_CROP_Y = 0

# AFTER (fixed):
BROWSER_CHROME_HEIGHT = 150  # Tabs (25px) + nav bar (30px) + search bar (40px) + bookmarks (30px) + margin
FALLBACK_SHORTS_CROP_Y = BROWSER_CHROME_HEIGHT
FALLBACK_SHORTS_CROP_H = SRC_H - BROWSER_CHROME_HEIGHT  # 930 instead of 1080
```

This single change fixes clips 2 and 4 immediately even when detection fails.

### Fix 2: Improve Detection for Dark Content (HIGH)

The `avg_brightness < 40` rejection is too aggressive. YouTube Shorts content on a dark background legitimately has low average brightness because 60%+ of the frame is black letterbox/pillarbox.

**Change**: Instead of rejecting based on average brightness of the entire crop, check only the **video content rows** (rows with variance > 500):

```python
# BEFORE:
avg_brightness = np.mean(detected_region)
if avg_brightness < 40:
    # Falls back... losing the correct crop_y=100

# AFTER:
row_brightness = np.mean(detected_region, axis=1)
row_variance = np.var(detected_region.astype(float), axis=1)
content_rows = row_brightness[row_variance > 500]

if len(content_rows) == 0:
    # Truly no content — use fallback
    ...
elif len(content_rows) < 50:
    # Very little content — still use detected crop (preserves crop_y) but flag as sparse
    log.info("Sparse content: %d active rows", len(content_rows))
else:
    # Normal content
    avg_content_brightness = np.mean(content_rows)
    if avg_content_brightness < 25:
        # Actually dark even where there IS content
        ...
```

### Fix 3: Browser Chrome Detection (MEDIUM)

Add explicit browser chrome detection instead of relying on a fixed Y offset. This makes the system robust to different browser configurations (bookmarks bar on/off, compact mode, etc.)

```python
def _detect_browser_chrome_bottom(gray_frame) -> int:
    """
    Scan from top to find where browser chrome ends.
    
    Browser chrome characteristics:
    - Tab bar: mixed brightness with high std (text on dark bg), y=0-30
    - Navigation bar: uniform medium brightness, y=30-60
    - Search/address bar: has distinctive search icon patterns, y=40-90
    - Bookmarks bar (optional): medium brightness with text, y=60-100
    
    After chrome: either page content (bright) or black (YouTube dark mode)
    
    Returns y coordinate where chrome ends (first pure-content row).
    """
    h, w = gray_frame.shape
    
    # Strategy: Find the last row that has "UI characteristics" in the top 200px
    # UI rows have: medium brightness (20-80), moderate std (10-50), 
    # and often have horizontal uniformity (search bars, nav bars)
    
    chrome_bottom = 0
    
    for y in range(min(250, h)):
        row = gray_frame[y, :]
        row_mean = np.mean(row)
        row_std = np.std(row.astype(float))
        
        # Browser UI signatures:
        # 1. Tab bar: mean 20-90, std > 15 (mixed text/icons on dark bg)
        # 2. Address/search bar: mean 30-60, distinctive icon bumps
        # 3. Flat chrome areas: mean 30-50, std < 5
        
        is_chrome = False
        
        if 15 < row_mean < 100 and row_std > 15:
            # Tab bar or nav with icons
            is_chrome = True
        elif 25 < row_mean < 55 and row_std < 8:
            # Flat chrome panel (dark mode nav bar)
            is_chrome = True
        elif 35 < row_mean < 65 and 0.5 < row_std < 3:
            # Search bar background (very uniform)
            is_chrome = True
        
        if is_chrome:
            chrome_bottom = y + 1
    
    # Add safety margin (10px)
    chrome_bottom = min(chrome_bottom + 10, 250)
    
    # Minimum: never less than 100px (basic safety)
    return max(chrome_bottom, 100)
```

### Fix 4: Aspect-Aware Scaling for Desktop Section (HIGH)

The current approach scales the crop to fill the entire 1080×1248 desktop section regardless of aspect ratio. For portrait content that nearly fills the source viewport, this creates a "too zoomed in" effect and clips captions.

**New approach**: Detect the video's aspect ratio and apply **fit-within** scaling (with black padding) instead of **fill** scaling when the content doesn't naturally match the output aspect.

```python
def _compute_desktop_filter(crop_w, crop_h, crop_x, crop_y, content_aspect_class):
    """
    Generate FFmpeg filter for desktop section based on content type.
    
    content_aspect_class:
      - 'portrait_narrow': Tall 9:16 (e.g., TikTok) — letterbox is OK
      - 'portrait_wide': Wide portrait (e.g., iPad 3:4) — needs careful fitting
      - 'landscape': 16:9 or wider — standard crop+scale
    """
    target_w = OUT_W       # 1080
    target_h = DESKTOP_H   # 1248
    target_aspect = target_w / target_h  # 0.865
    
    source_aspect = crop_w / crop_h
    
    if source_aspect <= target_aspect:
        # Content is narrower than target — fit by height, pad sides (or fill width)
        # This is the normal case for portrait videos
        # Scale to fit within 1080x1248, maintaining aspect ratio
        scale_filter = (
            f"crop={crop_w}:{crop_h}:{crop_x}:{crop_y},"
            f"scale={target_w}:{target_h}:force_original_aspect_ratio=decrease:flags=lanczos,"
            f"pad={target_w}:{target_h}:(ow-iw)/2:(oh-ih)/2:color=black,"
            f"setsar=1:1"
        )
    else:
        # Content is wider than target — fit by width, pad top/bottom
        # This handles iPad/wider aspect ratios
        scale_filter = (
            f"crop={crop_w}:{crop_h}:{crop_x}:{crop_y},"
            f"scale={target_w}:{target_h}:force_original_aspect_ratio=decrease:flags=lanczos,"
            f"pad={target_w}:{target_h}:(ow-iw)/2:(oh-ih)/2:color=black,"
            f"setsar=1:1"
        )
    
    return scale_filter
```

Key insight: Using `force_original_aspect_ratio=decrease` with `pad` ensures:
- Content is never stretched/distorted
- Content is centered within the desktop section
- Black bars appear naturally where needed
- Captions at edges of the source are preserved (not clipped)

### Fix 5: Content Bounds Detection Within Desktop (MEDIUM)

For clips 2 & 4, the actual video content occupies only ~35-40% of the desktop section vertically (y=385-850 out of 1248). The rest is black. Instead of cropping the entire desktop half and scaling, we should:

1. Detect the actual video rectangle within the desktop
2. Crop tightly to that rectangle (with small padding for captions)
3. Scale that to fill the desktop section

```python
def _find_video_bounds_in_desktop(gray_desktop, chrome_bottom):
    """
    Find the actual video content rectangle within the desktop frame,
    below browser chrome.
    
    Returns (x, y, w, h) of the video content, or None if not found.
    """
    search_region = gray_desktop[chrome_bottom:, :]
    h, w = search_region.shape
    
    # Row analysis: find contiguous bright/high-variance region
    row_variance = np.var(search_region.astype(float), axis=1)
    row_brightness = np.mean(search_region, axis=1)
    
    # Content rows: variance > 400 OR brightness > 50
    is_content = (row_variance > 400) | (row_brightness > 50)
    
    # Find first and last content rows
    content_indices = np.where(is_content)[0]
    if len(content_indices) < 30:  # Need at least 30 rows of content
        return None
    
    top = content_indices[0]
    bottom = content_indices[-1]
    
    # Column analysis within content rows
    content_strip = search_region[top:bottom+1, :]
    col_brightness = np.mean(content_strip, axis=0)
    col_variance = np.var(content_strip.astype(float), axis=0)
    
    is_content_col = (col_variance > 200) | (col_brightness > 40)
    content_cols = np.where(is_content_col)[0]
    
    if len(content_cols) < 50:
        return None
    
    left = content_cols[0]
    right = content_cols[-1]
    
    # Add padding for captions (20px each side)
    pad = 20
    top = max(0, top - pad) + chrome_bottom
    bottom = min(gray_desktop.shape[0], bottom + pad + chrome_bottom)
    left = max(0, left - pad)
    right = min(w, right + pad)
    
    return (left, top, right - left, bottom - top)
```

---

## Implementation Priority

### Phase 1 — Immediate Fixes (blocks user testing)

1. **Fix fallback `crop_y` from 0 to 150** — 1 line change, fixes clips 2,4 fallback path
2. **Fix brightness rejection threshold** — prevents false fallback for dark content

### Phase 2 — Robustness (next iteration)

3. **Add `force_original_aspect_ratio=decrease` + `pad`** to FFmpeg filter — fixes clip 3 zoom
4. **Add video bounds detection** — finds actual video rectangle, improves all clips

### Phase 3 — Polish (future)

5. **Dynamic browser chrome detection** — handles different browser configs
6. **Content aspect classification** — portrait_narrow vs portrait_wide vs landscape

---

## Specific Code Changes (Phase 1)

### Change 1: Fix fallback Y coordinate

```python
# In compositor.py, around line 30:

# BEFORE:
FALLBACK_SHORTS_CROP_H = SRC_H
FALLBACK_SHORTS_CROP_Y = 0

# AFTER:
BROWSER_CHROME_HEIGHT = 150  # Skip browser UI (tabs + nav + search + bookmarks + margin)
FALLBACK_SHORTS_CROP_H = SRC_H - BROWSER_CHROME_HEIGHT  # 930px
FALLBACK_SHORTS_CROP_Y = BROWSER_CHROME_HEIGHT  # Start below chrome
```

### Change 2: Fix dark content rejection

```python
# In _detect_desktop_content(), around line 290:

# BEFORE:
avg_brightness = np.mean(detected_region)
if avg_brightness < 40:
    log.warning("Detected region too dark (avg=%.1f), using fallback", avg_brightness)
    return (FALLBACK_SHORTS_CROP_W, FALLBACK_SHORTS_CROP_H,
            FALLBACK_SHORTS_CROP_X, FALLBACK_SHORTS_CROP_Y)

# AFTER:
# Check brightness only in rows that have actual content (high variance)
row_variance = np.var(detected_region.astype(float), axis=1)
content_mask = row_variance > 400
content_row_count = np.sum(content_mask)

if content_row_count < 30:
    log.warning("Too few content rows (%d), using fallback", content_row_count)
    return (FALLBACK_SHORTS_CROP_W, FALLBACK_SHORTS_CROP_H,
            FALLBACK_SHORTS_CROP_X, FALLBACK_SHORTS_CROP_Y)

# Region has enough content rows — keep the detected crop (preserves chrome-free crop_y)
content_rows_brightness = np.mean(detected_region[content_mask], axis=1)
avg_content = np.mean(content_rows_brightness)
log.info("Content brightness: %.1f (from %d active rows of %d total)", 
         avg_content, content_row_count, detected_region.shape[0])
```

### Change 3: Aspect-preserving scale in FFmpeg filter

```python
# In export_clip(), the filter_complex for desktop:

# BEFORE:
filter_complex = (
    f"[0:v]crop={desk_w}:{desk_h}:{desk_x}:{desk_y},"
    f"scale={OUT_W}:{DESKTOP_H}:flags=lanczos,setsar=1:1[desktop];"
)

# AFTER:
filter_complex = (
    f"[0:v]crop={desk_w}:{desk_h}:{desk_x}:{desk_y},"
    f"scale={OUT_W}:{DESKTOP_H}:force_original_aspect_ratio=decrease:flags=lanczos,"
    f"pad={OUT_W}:{DESKTOP_H}:(ow-iw)/2:(oh-ih)/2:color=black,"
    f"setsar=1:1[desktop];"
)
```

---

## Expected Results After Fixes

| Clip | Before | After |
|------|--------|-------|
| **Clip 1** | ✅ Fine (letterboxed portrait) | ✅ Same — `force_original_aspect_ratio` preserves current behavior |
| **Clip 2** | ❌ Browser tabs/search bar visible | ✅ Fallback y=150 skips chrome; better detection avoids false fallback |
| **Clip 3** | ❌ Too zoomed, caption cut | ✅ `force_original_aspect_ratio=decrease` + `pad` fits content without stretching, preserves captions |
| **Clip 4** | ❌ Browser tabs/search bar visible | ✅ Same fix as clip 2 |

---

## Testing Checklist

- [ ] Clip with YouTube Shorts (dark, small portrait video in center) — no chrome
- [ ] Clip with 9:16 TikTok content (fills viewport) — caption preserved, not over-zoomed
- [ ] Clip with 16:9 landscape video (standard YouTube) — normal crop
- [ ] Clip with very dark content (avg < 40) — doesn't false-fallback
- [ ] Clip with bookmarks bar visible — chrome detection handles extra height
