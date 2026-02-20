# How to Apply Desktop Crop Fix

The `compositor.py` file has accumulated syntax errors from incomplete edits.

## Option 1: Quick Fix (Recommended)

1. **Restore clean compositor.py** from git:
   ```bash
   cd "C:\Users\Yeyian PC\Desktop\LiveReactionEditor\LiveReactionEditor-v3"
   git checkout core/shorts_factory/compositor.py
   ```

2. **Add the new function** after `_identify_platform()` function (around line 810):
   - Copy function from `fix_compositor_insert.py`
   - Insert it right after the `_identify_platform()` function ends

3. **Test it**:
   ```bash
   python debug_desktop_crop_v2.py "C:\Users\Yeyian PC\Videos\ContentBot\shorts_factory\inbox\17.mp4" 5.0
   ```

## Option 2: Manual Fix

If git restore isn't an option, manually:

1. **Find line ~1378** where `_detect_desktop_content` is called
2. **The function doesn't exist** - that's why it breaks
3. **Add the function** from `fix_compositor_insert.py` anywhere before line 1378
4. **Remove orphaned code blocks** (lines 841-1050) - these are incomplete edits

## What the Fix Does

The new `_detect_desktop_content()` function:

1. ✅ **Finds peak brightness** (center of video player)
2. ✅ **Expands outward** until sharp drop (video edge)
3. ✅ **Trims dark edges** (Scorecard panel ~20-40 brightness)
4. ✅ **Adds 10px safety margin** on left (no Scorecard leakage)
5. ✅ **Enforces aspect ratio** (1080/1248 = 0.865)
6. ✅ **Skips browser UI** (top 100px always excluded)

## Expected Result

Before:
- Desktop region shows Scorecard panel (26M views, graph, stats)
- Browser tabs/address bar visible
- Video content off-center or cut off

After:
- **Clean video player only**
- No browser UI
- No Scorecard panel
- Full person visible
- Caption preserved
- Fills desktop section perfectly

## Testing

Run on a test video:
```bash
cd "C:\Users\Yeyian PC\Desktop\LiveReactionEditor\LiveReactionEditor-v3"
python debug_desktop_crop_v2.py "PATH_TO_TEST_VIDEO.mp4" 5.0
```

Check `debug_output_v2/3_cropped_result.png` - should show ONLY video content, no UI.

## Files

- `debug_desktop_crop_v2.py` - Standalone test script with working detection
- `fix_compositor_insert.py` - The function to insert into compositor.py
- `compositor.py.backup_broken` - Backup of broken version (don't use this)

## Next Steps

Once fixed and tested:
1. Process a batch of videos through shorts factory
2. Check exported shorts - desktop region should be clean
3. Upload to YouTube!
