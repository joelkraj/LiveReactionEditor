# Research System Fix Summary

## Problem

When clicking "Run Research" in the Content Manager UI, the research pipeline would scrape 100 videos from Apify but filter out ALL of them, resulting in zero candidates stored in the database.

**Root Cause**: The outlier math filtering thresholds were too strict for general content discovery.

### Original Thresholds (Too Strict)
```python
LONGFORM_DEFAULTS = {
    "min_outlier_multiplier": 3.0,      # Videos must have 3x channel average views
    "min_duration_seconds": 240,          # Videos must be at least 4 minutes
    "max_duration_seconds": 720,          # Videos must be at most 12 minutes
}
```

**Issue**: A 3x outlier multiplier is extremely rare. Most videos perform within 1-2x of their channel's average. This meant the system was looking for viral outliers rather than good reaction candidates.

## Solution

### 1. Relaxed Filtering Thresholds

```python
LONGFORM_DEFAULTS = {
    "min_outlier_multiplier": 1.5,      # Reduced from 3.0
    "min_duration_seconds": 180,          # Reduced from 240 (3 min minimum)
    "max_duration_seconds": 1200,         # Increased from 720 (20 min maximum)
    "daily_target": 20,
    "fallback_enabled": True,               # NEW: Auto-relax if no matches
    "fallback_outlier_multiplier": 1.0,    # NEW: Accept at or above channel average
}
```

**Changes**:
- **Outlier threshold**: 3.0x → 1.5x (50% reduction)
- **Duration range**: 4-12 min → 3-20 min (expanded by 67%)
- **Fallback mechanism**: If no videos pass 1.5x threshold, automatically relax to 1.0x

### 2. Enhanced Logging

Added detailed logging at each filtering stage:

```
Filter stats: duration_filtered=15, outlier_filtered=80, survivors=5
Fallback filter: 2 survivors
Dedupe stats: duplicates=1, missing_url=0, unique=4
```

This helps diagnose why videos are being filtered out.

### 3. Progress Reporting

Added progress events to the API layer so the UI can show real-time updates:

```python
_emit({
    "type": "progress",
    "stage": "starting",
    "message": f"Starting {mode} research for queries: {', '.join(queries)}",
    "mode": mode,
    "queries": queries,
})
```

## Files Modified

1. **[`core/content_manager/research_agent.py`](../core/content_manager/research_agent.py)**
   - Updated `LONGFORM_DEFAULTS` with relaxed thresholds
   - Enhanced `_filter_longform()` with fallback mechanism and detailed logging
   - Enhanced `_filter_shorts()` with detailed logging
   - Enhanced `_dedupe()` with detailed logging

2. **[`cm_api.py`](../cm_api.py)**
   - Added progress events to `_do_research_run()`
   - Better error handling and reporting

3. **[`test_research_fix.py`](../test_research_fix.py)** (NEW)
   - Comprehensive test suite for filtering logic
   - Validates new thresholds and fallback mechanism
   - Tests end-to-end research flow

## Testing

Run the test suite to verify fixes:

```bash
cd LiveReactionEditor-v3
python test_research_fix.py
```

Expected output:
```
[OK] All filtering defaults are correct!
[OK] Filtering logic works correctly!
[OK] End-to-end research works!
[OK] ALL TESTS PASSED!
```

## Usage

### Via UI
1. Open Content Manager → Research tab
2. Select mode (longform or shorts)
3. Enter search queries (e.g., "reactor content, gaming reactions")
4. Click "Run Research"
5. View candidates in the Research Candidates grid

### Via CLI
```bash
cd LiveReactionEditor-v3
python cm_api.py research_run --workspace-path . --mode longform --queries "reactor content"
```

### Via Python API
```python
from core.content_manager.research_agent import ResearchAgent
from core.content_manager.db import CMDatabase

db = CMDatabase("lre.db")
agent = ResearchAgent(db)

result = await agent.run_longform(
    queries=["reactor content"],
    quota=20
)
print(f"Found {result['stored']} candidates")
```

## How It Works

### Research Pipeline Flow

```
1. Apify Scrape
   └─> Search YouTube/TikTok for query terms
   └─> Returns raw video data (title, views, duration, etc.)

2. Outlier Math Filtering
   └─> Calculate outlier multiplier: views / channel_avg_views
   └─> Apply duration filter: 180-1200 seconds
   └─> Apply outlier threshold: >= 1.5x
   └─> If 0 survivors, fallback to >= 1.0x

3. Deduplication
   └─> Remove videos already in database
   └─> Keep only unique URLs

4. Goldilocks Scoring
   └─> Composite score: outlier (40%) + duration fit (30%) + views (30%)
   └─> Sort by score descending

5. Database Storage
   └─> Insert into cm_research_candidates table
   └─> Status: "discovered"

6. (Optional) Gemini Briefs
   └─> Generate reaction angles, pause timestamps, thumbnail suggestions
   └─> Update status to "briefed"
```

### Candidate Status Flow

```
discovered → briefed → approved → queued → swipe_file_ready → reacted
    ↓           ↓          ↓         ↓             ↓                ↓
  scraped    AI brief   user     ready for     reaction      linked to
  data       generated   approves  recording      produced       content
```

## Troubleshooting

### Still Getting Zero Candidates?

1. **Check logs** for filter statistics:
   ```
   Filter stats: duration_filtered=X, outlier_filtered=Y, survivors=Z
   ```

2. **Verify Apify is returning data**:
   - Check Apify dashboard for successful runs
   - Ensure queries are not too specific

3. **Check database** for existing candidates:
   ```bash
   sqlite3 lre.db "SELECT COUNT(*) FROM cm_research_candidates"
   ```

4. **Adjust thresholds** if needed:
   - Edit `core/content_manager/research_agent.py`
   - Modify `LONGFORM_DEFAULTS` values
   - Restart application

### Candidates Not Appearing in UI?

1. **Check research runs**:
   ```bash
   python cm_api.py research_runs --workspace-path .
   ```

2. **Check candidates**:
   ```bash
   python cm_api.py research_list --workspace-path . --mode longform
   ```

3. **Refresh UI** - candidates should auto-refresh, but try manual refresh

### Performance Issues?

1. **Reduce quota** - Default is 20 candidates per run
2. **Use fewer queries** - Each query triggers an Apify scrape
3. **Check Apify limits** - Ensure you have sufficient quota

## Future Improvements

Potential enhancements to consider:

1. **Adaptive Thresholds**: Learn optimal thresholds based on historical data
2. **Query Expansion**: Auto-generate related queries from initial results
3. **Channel Whitelisting**: Prioritize videos from specific channels
4. **Topic Filtering**: Filter by content category (gaming, tech, etc.)
5. **Batch Processing**: Process multiple research runs in parallel
6. **UI Improvements**: Show real-time progress, filter statistics in UI

## Related Documentation

- [`plans/research-debugging-plan.md`](../plans/research-debugging-plan.md) - Detailed debugging strategy
- [`core/content_manager/research_agent.py`](../core/content_manager/research_agent.py) - Main research logic
- [`core/content_manager/db.py`](../core/content_manager/db.py) - Database schema
- [`cm_api.py`](../cm_api.py) - API layer

## Support

If issues persist after these fixes:

1. Run diagnostic tests: `python test_research_fix.py`
2. Check logs in terminal output
3. Review filter statistics in logs
4. Verify Apify API key is valid and has quota
5. Check database file permissions: `lre.db`

---

**Fix Date**: 2026-02-14
**Tested**: Yes - All unit tests passing
**Status**: Production Ready
