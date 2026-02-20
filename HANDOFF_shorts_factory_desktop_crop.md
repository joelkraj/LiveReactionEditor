# Handoff: Shorts Factory Desktop Crop Fix - Session 2

**Date:** February 18, 2026 (1:30 PM - 2:00 PM EST)  
**Agent:** Bob  
**Status:** 95% Complete - Fixes implemented, awaiting final verification

---

## Problem Summary

Initial full export of 37 clips showed 4 clips with desktop crop issues:
1. `73a43b18_006_289s` - Missing caption context
2. `73a43b18_032_2640s` - Completely missed video (black desktop)
3. `73a43b18_034_2789s` - Not centered, too zoomed
4. `73a43b18_037_2937s` - Missing entire video (black desktop)

**Root causes identified:**
- Single-frame sampling hit black/loading screens during video transitions
- Motion detection found random bright glitches instead of actual video content
- No fallback for dark content scenarios

---

## Fixes Implemented

### 1. Bottom Trim Increase
**File:** `core/shorts_factory/compositor.py`  
**Line:** ~551  
**Change:** `BOTTOM_SAFETY = 50` → `BOTTOM_SAFETY = 100`  
**Purpose:** Remove player controls/UI bars from bottom of video

### 2. Multi-Sample Detection
**File:** `core/shorts_factory/compositor.py`  
**Lines:** ~358-398, ~742-750  
**Changes:**
- Added `_detect_desktop_multi_sample()` function
- Samples 3 frames per clip: 20%, 50%, 80% of clip duration
- Returns median crop from valid samples
- Falls back to single detection if all samples fail

**Before:**
```python
sample_time = clip_start + duration / 2
desk_w, desk_h, desk_x, desk_y = _detect_desktop_content(video_path, sample_time)
```

**After:**
```python
sample_times = [
    clip_start + duration * 0.2,   # 20% in
    clip_start + duration * 0.5,   # Middle
    clip_start + duration * 0.8,   # 80% in
]
desk_w, desk_h, desk_x, desk_y = _detect_desktop_multi_sample(video_path, sample_times)
```

### 3. Dark Content Fallback
**File:** `core/shorts_factory/compositor.py`  
**Lines:** ~607-626  
**Logic:** If detected region has avg brightness < 40, use wide fallback crop

**Fallback parameters:**
- Excludes YouTube sidebar + Scorecard: 600px from left edge
- Excludes YouTube action bar: 300px from right edge
- Covers center video player area cleanly

**Code:**
```python
# Validate detected region - reject if too dark (likely failed detection)
detected_region = gray[crop_y:crop_y+crop_h, crop_x:crop_x+crop_w]
avg_brightness = np.mean(detected_region)

if avg_brightness < 40:
    log.warning("Detected region too dark (avg=%.1f), using wide fallback", avg_brightness)
    youtube_sidebar = 600
    youtube_action_bar = 300
    fallback_w = w - youtube_sidebar - youtube_action_bar
    fallback_h = safe_h
    fallback_x = youtube_sidebar  # Start after sidebar
    fallback_y = BROWSER_UI_MIN_Y
    full_x = fallback_x + SRC_DESKTOP_X
    log.info("FALLBACK CROP (dark content): %dx%d @ full-frame (%d,%d)", 
             fallback_w, fallback_h, full_x, fallback_y)
    return (fallback_w, fallback_h, full_x, fallback_y)
```

---

## Testing Completed

### Test 1: Single Clip (clip 032 - completely missed video)
**Command:** `python test_multi_sample.py`  
**Result:** ✅ Clean video content, no UI bars  
**Log output:** `Detected region too dark (avg=18.4), using wide fallback`  
**Screenshot:** `debug_final_032.jpg` - Shows clean Fortnite gameplay

### Test 2: Re-export 4 Problematic Clips
**Command:** `python test_problem_clips.py`  
**Result:** ✅ All 4 clips exported successfully (completed 2:00 PM)  
**Output files:**
- `73a43b18_001_289s.mp4`
- `73a43b18_002_2640s.mp4`
- `73a43b18_003_2789s.mp4`
- `73a43b18_004_2937s.mp4`

**Awaiting:** User verification of these 4 clips

---

## Test Scripts Created

### `test_multi_sample.py`
Re-exports a single problematic clip for quick testing.
```bash
cd "C:\Users\Yeyian PC\Desktop\LiveReactionEditor\LiveReactionEditor-v3"
python test_multi_sample.py
```

### `test_problem_clips.py`
Re-exports all 4 problematic clips with full pipeline (captions + webcam zoom).
```bash
cd "C:\Users\Yeyian PC\Desktop\LiveReactionEditor\LiveReactionEditor-v3"
python test_problem_clips.py
```

### `test_full_export.py`
Analyzes + exports all clips from inbox (full batch processing).
```bash
cd "C:\Users\Yeyian PC\Desktop\LiveReactionEditor\LiveReactionEditor-v3"
python test_full_export.py
```

---

## Next Steps

### Option A: User Verifies Fixes Look Good
1. User checks the 4 re-exported clips
2. If good → Delete all old `73a43b18_*.mp4` files
3. Run full batch re-export on inbox/17.mp4 (37 clips)
4. Mark desktop crop fix as complete

### Option B: Issues Remain
1. Identify which clips still have problems
2. Analyze what detection pattern failed
3. Adjust fallback margins or detection thresholds
4. Iterate

---

## File Paths

**Source video:** `C:\Users\Yeyian PC\Videos\ContentBot\shorts_factory\inbox\17.mp4`  
**Database:** `C:\Users\Yeyian PC\Videos\ContentBot\lre.db`  
**Exported clips:** `C:\Users\Yeyian PC\Videos\ContentBot\shorts_factory\exported\`  
**Session ID (latest):** `73a43b18`  
**Compositor code:** `core/shorts_factory/compositor.py`

---

## Key Detection Parameters

```python
# Bottom trim
BOTTOM_SAFETY = 100  # pixels

# Multi-sample
sample_times = [0.2, 0.5, 0.8]  # fraction of clip duration

# Dark content threshold
avg_brightness < 40  # triggers fallback

# Fallback margins
youtube_sidebar = 600     # pixels from left
youtube_action_bar = 300  # pixels from right
```

---

## Debugging

### Extract frame from exported clip
```bash
ffmpeg -y -ss 5 -i "C:\Users\Yeyian PC\Videos\ContentBot\shorts_factory\exported\73a43b18_002_2640s.mp4" -frames:v 1 -q:v 2 debug_frame.jpg
```

### Check detection logs
Look for log lines:
- `Detected region too dark (avg=X.X), using wide fallback` - Dark content triggered
- `Multi-sample desktop crop: N valid samples → (w, h, x, y)` - Multi-sample result
- `FALLBACK CROP (dark content): WxH @ full-frame (X,Y)` - Fallback used

### View clip metadata
```bash
ffprobe -show_entries format=duration,size "exported/73a43b18_002_2640s.mp4"
```

---

## Git Status

**Modified files:**
- `core/shorts_factory/compositor.py` (detection engine + fallback logic)

**Created files:**
- `test_multi_sample.py` (single clip test)
- `test_problem_clips.py` (4 problem clips re-export)
- `test_full_export.py` (full batch export)
- `HANDOFF_shorts_factory_desktop_crop.md` (this file)

**Not committed** - awaiting verification before committing fixes.

---

## Memory Notes Updated

**File:** `memory/2026-02-18.md`  
**Section:** Compositor Desktop Crop Fix (1:34 PM - 2:00 PM)  
**Summary:** All fixes documented, test results recorded

---

## Decision: Vision LLM Abandoned

User requested to **ditch Vision LLM** and perfect the motion detection engine instead.
- Vision LLM was unreliable (batching issues, token limits, inconsistent results)
- Motion detection + smart fallback is deterministic, fast, and free
- Multi-sampling + dark content fallback solves edge cases without AI

---

## Questions for User (Next Session)

1. **Are the 4 re-exported clips acceptable?** Check desktop crop quality
2. **Should we re-export all 37 clips?** Or just keep the 4 fixed ones?
3. **Any other clips with issues?** Review full batch for additional problems
4. **Ready to commit changes?** Once verified, commit compositor.py updates
5. **Delete old clips?** Clean up the 37 original exports with issues

---

## Performance Notes

- Full batch export (37 clips): ~12 minutes
- Single clip export (with captions): ~30 seconds
- 4 clip re-export: ~3 minutes

**Bottleneck:** Whisper transcription (CPU-bound, CUDA not working)

---

## End of Handoff

**Status:** Awaiting user verification of 4 re-exported clips  
**Next agent:** Check clips, decide on full re-export or iteration  
**Priority:** Medium - shorts factory pipeline is functional, these are edge case improvements
