# Research System Debugging Plan

## Problem Statement
When clicking the "Run Research" button in the UI, nothing happens despite Apify showing usage on the dashboard. The research pipeline should discover high-quality candidates for potential reactions but is not producing any candidates.

## System Architecture Overview

```mermaid
flowchart TD
    A[UI: Run Research Button] -->|runResearch| B[contentManagerStore.ts]
    B -->|callCMApi| C[Tauri Backend: cm_command]
    C -->|spawn subprocess| D[cm_api.py: cmd_research_run]
    D -->|_do_research_run| E[ResearchAgent: run_longform/run_shorts]
    E -->|ApifyAdapter| F[Apify API: YouTube/TikTok Scrapers]
    F -->|raw videos| E
    E -->|filtering| G[Outlier Math & Duration Filters]
    G -->|survivors| E
    E -->|dedupe| H[Database: candidate_url_exists]
    H -->|unique| E
    E -->|store| I[Database: add_research_candidates_bulk]
    I -->|success| J[Update Research Run: completed]
    J -->|return| D
    D -->|_emit JSON| C
    C -->|cm_event| B
    B -->|loadResearchCandidates| K[UI: Display Candidates]
```

## Potential Failure Points

### 1. Apify API Configuration Issues
**Location**: [`LiveReactionEditor-v3/core/content_manager/apify_adapter.py`](LiveReactionEditor-v3/core/content_manager/apify_adapter.py:50-55)

**Symptoms**:
- Apify dashboard shows API calls (token is valid)
- No candidates appear in UI
- Python subprocess might complete with empty results

**Root Causes**:
- APIFY_API_TOKEN is set but Apify client initialization fails
- Actor IDs are incorrect or deprecated
- Apify API returns results but parsing fails
- Network timeouts or rate limiting

**Debug Steps**:
```bash
# Check if APIFY_API_TOKEN is set
cat LiveReactionEditor-v3/.env | grep APIFY

# Test Apify connectivity manually
cd LiveReactionEditor-v3
python -c "
from core.content_manager.apify_adapter import ApifyAdapter
import asyncio
async def test():
    apify = ApifyAdapter()
    videos = await apify.search_youtube(['test query'], max_results=5)
    print(f'Found {len(videos)} videos')
    print(f'First video: {videos[0] if videos else None}')
asyncio.run(test())
"
```

**Expected Output**: Should show video data with source_url, source_title, etc.

### 2. Tauri Subprocess Spawning Issues
**Location**: [`LiveReactionEditor-v3/lre-app/src-tauri/src/lib.rs`](LiveReactionEditor-v3/lre-app/src-tauri/src/lib.rs:1296-1392)

**Symptoms**:
- Clicking button shows no feedback
- No loading state appears
- Browser console shows errors

**Root Causes**:
- Subprocess fails to spawn (Python not in PATH)
- Subprocess crashes silently
- stdout/stderr not captured properly
- JSON parsing fails on output

**Debug Steps**:
1. Open browser DevTools Console
2. Click "Run Research" button
3. Look for errors in console
4. Check Tauri logs in terminal

**Expected Behavior**: Should see `cm_event` emissions with research progress

### 3. Error Handling and Logging Issues
**Location**: Multiple files in the chain

**Symptoms**:
- Research runs complete with 0 candidates
- No error messages displayed
- Silent failures

**Root Causes**:
- Exceptions caught but not logged
- Errors swallowed in try/catch blocks
- Logging not configured properly
- JSON parsing errors not propagated

**Debug Steps**:
```bash
# Run research with verbose logging
cd LiveReactionEditor-v3
python cm_api.py research_run \
  --workspace-path . \
  --mode longform \
  --queries "test query" \
  2>&1 | tee research_debug.log
```

**Expected Output**: Should see detailed logs from each stage

### 4. Database Schema or Insertion Issues
**Location**: [`LiveReactionEditor-v3/core/content_manager/db.py`](LiveReactionEditor-v3/core/content_manager/db.py:974-996)

**Symptoms**:
- Apify returns videos
- Filtering produces survivors
- No candidates in database

**Root Causes**:
- Database file not created or corrupted
- Schema migration failed
- IntegrityError on duplicate URLs (all filtered out)
- Transaction not committed

**Debug Steps**:
```bash
# Check database exists and has correct schema
cd LiveReactionEditor-v3
sqlite3 lre.db ".schema cm_research_candidates"
sqlite3 lre.db "SELECT COUNT(*) FROM cm_research_candidates"
sqlite3 lre.db "SELECT * FROM cm_research_runs ORDER BY created_at DESC LIMIT 5"
```

**Expected Output**: Should show candidate table schema and any existing data

### 5. Filtering Logic Too Strict
**Location**: [`LiveReactionEditor-v3/core/content_manager/research_agent.py`](LiveReactionEditor-v3/core/content_manager/research_agent.py:338-413)

**Symptoms**:
- Apify returns many videos
- After filtering, 0 survivors
- All videos filtered out

**Root Causes**:
- `min_outlier_multiplier` set too high (default 3.0x)
- Duration range too narrow (240-720 seconds)
- All videos have 0 channel_avg_views
- Recency filter too strict for shorts

**Debug Steps**:
```bash
# Test filtering with relaxed constraints
cd LiveReactionEditor-v3
python -c "
from core.content_manager.research_agent import ResearchAgent
from core.content_manager.db import CMDatabase
db = CMDatabase('lre.db')
agent = ResearchAgent(db)

# Test with sample data
test_videos = [
    {
        'source_url': 'https://youtube.com/watch?v=test1',
        'source_title': 'Test Video 1',
        'source_channel': 'Test Channel',
        'source_views': 100000,
        'source_duration_seconds': 300,
        'channel_avg_views': 10000,
    }
]

survivors = agent._filter_longform(test_videos)
print(f'Input: {len(test_videos)}, Survivors: {len(survivors)}')
print(f'Survivors: {survivors}')
"
```

**Expected Output**: Should show videos that pass filters

### 6. Deduplication Removing All Candidates
**Location**: [`LiveReactionEditor-v3/core/content_manager/research_agent.py`](LiveReactionEditor-v3/core/content_manager/research_agent.py:415-426)

**Symptoms**:
- Filtering produces survivors
- After dedupe, 0 candidates
- All URLs marked as existing

**Root Causes**:
- Database already contains many candidates
- URL normalization issues
- Deduplication logic checking wrong table

**Debug Steps**:
```bash
# Check for existing URLs
cd LiveReactionEditor-v3
sqlite3 lre.db "SELECT source_url, COUNT(*) FROM cm_research_candidates GROUP BY source_url HAVING COUNT(*) > 1"
```

**Expected Output**: Should show any duplicate URLs

### 7. UI Not Refreshing Properly
**Location**: [`LiveReactionEditor-v3/lre-app/src/stores/contentManagerStore.ts`](LiveReactionEditor-v3/lre-app/src/stores/contentManagerStore.ts:762-773)

**Symptoms**:
- Candidates stored in database
- UI shows empty list
- Refresh button works

**Root Causes**:
- `researchLoading` state not cleared
- `loadResearchCandidates` not called after run
- React state not updating
- Filter defaults hiding all candidates

**Debug Steps**:
1. Open React DevTools
2. Click "Run Research"
3. Monitor `researchCandidates` state
4. Check if `loadResearchCandidates` is called

**Expected Behavior**: State should update with new candidates

## Diagnostic Checklist

### Phase 1: Configuration Verification
- [ ] APIFY_API_TOKEN is set in `.env`
- [ ] Token is valid (check Apify dashboard)
- [ ] Python environment has `apify-client` installed
- [ ] Database file `lre.db` exists and is accessible
- [ ] Workspace path is correct

### Phase 2: Manual CLI Testing
- [ ] Run `cm_api.py research_run` manually with test queries
- [ ] Check stdout for JSON output
- [ ] Verify database contains new research run
- [ ] Verify database contains new candidates
- [ ] Check for any error messages in stderr

### Phase 3: Tauri Integration Testing
- [ ] Click "Run Research" button in UI
- [ ] Check browser console for errors
- [ ] Check Tauri terminal output
- [ ] Verify subprocess is spawned
- [ ] Verify JSON is parsed correctly

### Phase 4: End-to-End Testing
- [ ] Complete research run from UI
- [ ] Candidates appear in UI
- [ ] Can approve/reject candidates
- [ ] Can generate briefs (longform)
- [ ] Can queue candidates for recording

## Fix Implementation Plan

### Priority 1: Add Comprehensive Logging
1. Add structured logging at each pipeline stage
2. Log input/output at each transformation
3. Log all exceptions with full stack traces
4. Add progress indicators for long operations

### Priority 2: Improve Error Handling
1. Propagate errors through entire chain
2. Display user-friendly error messages
3. Add retry logic for transient failures
4. Validate inputs before processing

### Priority 3: Add UI Feedback
1. Show detailed progress during research
2. Display stage-by-stage updates
3. Show candidate counts at each filter
4. Add error display with actionable messages

### Priority 4: Add Diagnostics Tools
1. Add "Test Apify Connection" button
2. Add "View Research Logs" panel
3. Add database inspection tools
4. Add configuration validation

## Testing Strategy

### Unit Tests
- Test ApifyAdapter with mock responses
- Test filtering logic with edge cases
- Test database operations
- Test deduplication logic

### Integration Tests
- Test full pipeline with real Apify
- Test error scenarios (network failure, invalid token)
- Test concurrent research runs
- Test database recovery

### Manual Testing
- Test with various query types
- Test with both longform and shorts modes
- Test with empty results from Apify
- Test with quota limits

## Success Criteria

1. **Functional**: Clicking "Run Research" produces candidates within 2 minutes
2. **Visible**: Candidates appear in UI immediately after completion
3. **Informative**: User sees progress and any errors
4. **Reliable**: Research runs complete successfully 95% of the time
5. **Debuggable**: Logs provide enough info to diagnose issues

## Rollback Plan

If fixes introduce new issues:
1. Revert to previous version of research_agent.py
2. Revert to previous version of cm_api.py
3. Clear database research tables if corrupted
4. Re-run Apify scraper manually to populate data
