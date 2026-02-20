# Fix Shorts Factory Desktop Region Capture

## Problem
The desktop region in batch-exported shorts is **including browser UI** (tabs, address bar, YouTube sidebar) instead of capturing **only the video player content**. The webcam and captions are working perfectly — only desktop region needs fixing.

**Workspace:** `C:\Users\Yeyian PC\Videos\ContentBot`
**Watcher:** Monitoring `shorts_factory/inbox/`
**Code:** `LiveReactionEditor-v3/core/shorts_factory/compositor.py`

## Root Cause Analysis

Looking at `compositor.py`, there are **two conflicting detection approaches**:

1. **`_detect_platform_and_crop()`** (lines ~700-760) — Simple platform-based hardcoded regions
2. **`_detect_desktop_content()`** (lines ~980+) — Complex motion/saliency analysis with multi-step refinement

The code appears to have been patched multiple times with different strategies layered on top of each other, creating:
- Inconsistent crop logic
- Browser UI not being properly excluded
- Letterbox detection over-trimming or under-trimming
- Desktop region not filling/scaling to fit the output area properly

## Current Behavior
- Desktop region shows browser tabs, address bar, YouTube sidebar/action rail
- Video player content is off-center or partially cropped
- Result does NOT fill the desktop section (top 65% of 1080x1920 output)

## Target Behavior
- Desktop region should capture **ONLY the video player** (no browser chrome)
- Should intelligently crop to 9:16 aspect ratio centered on the actual video content
- Must **stretch/scale/fill** the desktop section completely (1080x1248px output)
- Must handle various platforms: YouTube, YouTube Studio Analytics, TikTok, Reddit, Twitter/X

## Solution Strategy

### Phase 1: Simplify Detection Pipeline
**Goal:** Remove conflicting code paths, establish single source of truth

1. **Audit both functions** — Identify which parts work, which fail
2. **Merge into unified approach:**
   - Platform detection (YouTube vs TikTok vs generic)
   - Browser UI exclusion (ALWAYS skip top 80-120px)
   - Video player isolation (motion + brightness analysis)
   - Letterbox removal (black bar trimming)
   - Center-crop to 9:16 aspect

3. **Key principles:**
   - Start wide, trim inward (safer than expanding)
   - Use browser UI minimum Y offset (≥100px from desktop top)
   - Motion analysis to separate static UI from video
   - Brightness-based letterbox detection
   - Final center-crop at target aspect ratio

### Phase 2: Browser UI Exclusion
**Goal:** NEVER capture browser tabs, address bar, or top chrome

**Constants to enforce:**
```python
BROWSER_UI_MIN_Y = 100     # Never crop above this Y offset
BROWSER_UI_SAFE_Y = 120    # Preferred minimum to be safe
YT_SIDEBAR_LEFT_X = 250    # YouTube sidebar width
YT_ACTION_RAIL_RIGHT = 60  # YouTube action rail from right edge
```

**Detection steps:**
1. **Platform identification** (YouTube, TikTok, generic)
2. **Force Y offset:** crop_y = max(crop_y, BROWSER_UI_SAFE_Y)
3. **Horizontal bounds:**
   - YouTube: Skip left sidebar (x ≥ 250)
   - YouTube: Skip right action rail (trim 60-80px from right)
   - TikTok: Usually centered, but verify
4. **Verify brightness:** Top rows of crop should be bright (video content), not dark (browser UI)

### Phase 3: Video Player Isolation
**Goal:** Find the actual video rectangle within browser window

**Multi-frame motion analysis:**
- Extract 3-5 frames spaced 0.5s apart
- Compute pixel differences to find moving regions
- Static UI (sidebar buttons, address bar) = 0 motion
- Video content = consistent motion
- Build motion mask → find bounding box

**Saliency analysis (fallback for static content):**
- Compute local variance (text, images = high variance)
- Browser chrome (flat toolbars) = low variance
- Find largest high-variance region

**Brightness-based refinement:**
- Video content is typically brighter than UI
- Dark regions at edges = likely letterbox or UI panels
- Find brightest contiguous rectangle

### Phase 4: Letterbox Removal
**Goal:** Remove black bars from portrait videos

**Edge scanning:**
- Scan inward from left/right edges
- Find columns where brightness > threshold (video starts)
- Check for captions in letterbox (don't trim if text detected)
- Trim black bars while preserving caption overlay

**Bottom letterbox handling:**
- Many YouTube shorts have bottom letterbox with captions
- Detect via row brightness profile
- Keep if captions detected, trim if pure black

### Phase 5: Aspect Ratio & Scaling
**Goal:** Output crop that fills 1080x1248 desktop section perfectly

**Target dimensions:**
- Output desktop section: 1080w × 1248h (aspect 0.865)
- Input should be cropped to **match or exceed** this aspect
- FFmpeg will scale to fill (we want that)

**Crop logic:**
```python
# After all detection/trimming:
target_aspect = 1080 / 1248  # 0.865
current_aspect = crop_w / crop_h

if current_aspect > target_aspect:
    # Too wide — trim sides to match aspect
    new_w = int(crop_h * target_aspect)
    # Center the trim on video content center
    crop_x += (crop_w - new_w) // 2
    crop_w = new_w
elif current_aspect < target_aspect:
    # Too tall — trim top/bottom OR extend width
    # Prefer extending width if space available
    new_h = int(crop_w / target_aspect)
    if crop_y + new_h <= SRC_H:
        crop_h = new_h
    else:
        # Can't extend height, must trim width
        new_w = int(crop_h * target_aspect)
        crop_x += (crop_w - new_w) // 2
        crop_w = new_w
```

### Phase 6: Testing & Validation

**Test cases needed:**
1. **YouTube regular video** (sidebar + video player)
2. **YouTube Studio Analytics** (sidebar + analytics panel + small video)
3. **TikTok** (centered full-screen video)
4. **Reddit video post** (feed layout)
5. **Twitter/X video** (timeline layout)
6. **Portrait video with letterbox** (black bars on sides)
7. **Portrait video with captions** (text in letterbox area)

**Validation criteria:**
- ✅ No browser UI visible (tabs, address bar, toolbars)
- ✅ Video player content is centered
- ✅ Full desktop section filled (no black bars at output)
- ✅ Captions preserved (not cropped out)
- ✅ Content is recognizable (not over-cropped)

## Implementation Plan

### Step 1: Create test harness
- Extract single frame from test video at sample time
- Visualize detection steps (annotate image with bboxes)
- Save debug images showing:
  - Platform detection
  - Browser UI exclusion zone
  - Motion/saliency mask
  - Video player bbox
  - Letterbox detection
  - Final crop rectangle

### Step 2: Rewrite detection function
- **One unified function:** `_detect_desktop_crop_smart()`
- Clear step-by-step logic
- Extensive logging at each stage
- Fallback to safe defaults if any step fails

### Step 3: Implement browser UI guard
- Hard minimum Y offset
- Verify top rows of crop are bright (video content)
- If dark top rows detected, push crop down until bright

### Step 4: Implement aspect enforcement
- Always produce crop that matches output aspect (or taller)
- Let FFmpeg scale to fill

### Step 5: Test on real videos
- Run through test cases
- Review debug output images
- Iterate on thresholds/logic as needed

### Step 6: Deploy & monitor
- Update compositor.py
- Restart watcher if needed
- Monitor next batch export
- Collect feedback

## Code Structure (Proposed)

```python
def _detect_desktop_crop_smart(video_path, sample_time):
    """
    Unified desktop crop detection with browser UI exclusion.
    
    Returns (crop_w, crop_h, crop_x, crop_y) in full-frame coords.
    """
    # 1. Extract frame
    frame, gray = _extract_desktop_frame(video_path, sample_time)
    
    # 2. Platform detection
    platform = _identify_platform(gray)
    
    # 3. Browser UI exclusion zone
    safe_y = BROWSER_UI_SAFE_Y
    
    # 4. Video player isolation
    if platform in ("youtube", "youtube_analytics"):
        bbox = _detect_youtube_player(gray, safe_y)
    elif platform == "tiktok":
        bbox = _detect_tiktok_player(gray, safe_y)
    else:
        bbox = _detect_generic_player(gray, safe_y)
    
    # 5. Letterbox removal
    bbox = _trim_letterbox(gray, bbox)
    
    # 6. Aspect ratio enforcement
    crop_x, crop_y, crop_w, crop_h = _enforce_aspect_ratio(
        bbox, target_aspect=1080/1248
    )
    
    # 7. Translate to full-frame coords
    full_x = crop_x + SRC_DESKTOP_X
    return (crop_w, crop_h, full_x, crop_y)
```

## Next Steps

1. **Review this plan with Joel** — confirm approach makes sense
2. **Create debug/test script** — visualize detection on sample frames
3. **Implement unified detection function** — clean, well-structured
4. **Test on variety of inputs** — all platforms
5. **Deploy to production** — update compositor.py
6. **Monitor results** — ensure desktop regions are clean

## Notes

- The webcam detection is already working well (face-centered)
- Captions/subtitles are rendering correctly
- **Only the desktop region capture needs fixing**
- Core issue: browser UI is being included in the crop
- Solution: Strict Y-offset minimum + smarter video player detection

---

**Status:** Plan drafted, ready for review
**Next:** Implement debug visualization script
**ETA:** ~2-4 hours for implementation + testing
