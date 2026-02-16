# Research Agent Refinement Plan

## Goal
20+ qualified longform candidates daily, with researcher learning from performance.

---

## Current Architecture

```
┌─────────────────┐     ┌─────────────────┐     ┌─────────────────┐
│  VIP POLLING    │     │  DEEP SEARCH    │     │  CONTENT FILTER │
│  (working)      │     │  (just fixed)   │     │  (3-stage)      │
└────────┬────────┘     └────────┬────────┘     └────────┬────────┘
         │                       │                       │
         └───────────────────────┴───────────────────────┘
                                 │
                                 ▼
                        ┌─────────────────┐
                        │  CANDIDATES     │
                        │  (cm_research_*)│
                        └────────┬────────┘
                                 │
                                 ▼
                        ┌─────────────────┐
                        │  BRIEFS         │
                        │  (Gemini)       │
                        └────────┬────────┘
                                 │
                                 ▼
                        ┌─────────────────┐
                        │  APPROVAL       │
                        │  (manual)       │
                        └─────────────────┘
```

**Missing:** Feedback loop from performance → researcher

---

## Problems to Solve

### Problem 1: No Learning
Researcher makes same mistakes. Doesn't know what worked.

**Current state:**
- `cm_research_feedback` table exists but not populated
- No connection between uploaded videos and source candidates
- No VIP channel reputation tracking

**Needed:**
- Track which candidates became videos
- Track video performance
- Feed back into scoring

### Problem 2: Brief Quality Varies
Some briefs are generic. Don't give channel-specific angles.

**Current state:**
- Briefs generated from template
- Same prompt for all content types
- No customization per channel/pillar

**Needed:**
- Better prompts
- Channel-aware briefs
- Use more context (full transcript?)

### Problem 3: Deep Search Still Untested
Fixed bugs but haven't verified end-to-end with real queries.

**Current state:**
- NoneType comparison fixed
- Strict metadata rejection added
- Not tested at scale

**Needed:**
- Run actual deep search
- Check candidate quality
- Tune filters if needed

### Problem 4: No VIP Discovery
VIP list is manually curated. Should auto-discover high-performers.

**Current state:**
- `cm_vip_source_channels` table
- Manual add/remove
- No auto-discovery

**Needed:**
- Analyze which sources produce winners
- Suggest new VIPs from performance data
- Deprioritize underperformers

### Problem 5: No Strategic Analysis
No "strategist" that summarizes what's working and makes suggestions.

**Needed:**
- Periodic LLM analysis of performance
- Proactive recommendations
- Trend detection

---

## Implementation Plan

### Phase A: Verify Deep Search Works
1. Run deep search with real queries
2. Check candidate quality in DB
3. Verify filtering is working correctly
4. Tune thresholds if needed

### Phase B: Build Feedback Data Collection
1. Link candidates → uploaded videos
2. Track when candidate becomes content
3. Store video IDs with candidate records
4. Populate `cm_research_feedback` table

### Phase C: Analytics → Performance Tracking
1. Scrape YouTube analytics (views, CTR, retention)
2. Store in `cm_analytics`
3. Connect back to source candidate
4. Calculate "source performance score"

### Phase D: VIP Channel Reputation
1. Track hit rate per VIP channel
2. Weight VIP polling by reputation
3. Auto-suggest new VIPs from high performers
4. Alert on declining VIPs

### Phase E: Brief Quality Improvements
1. Analyze current brief quality
2. Improve prompts
3. Add channel/pillar context
4. Test with real content

### Phase F: Strategist Agent
1. Weekly performance summary (LLM)
2. Trending topic detection
3. Proactive suggestions
4. Telegram integration

---

## Files to Modify/Create

| File | Purpose |
|------|---------|
| `research_agent.py` | Core researcher logic |
| `content_filter.py` | Scoring improvements |
| `db.py` | Feedback tables, queries |
| `analytics_scraper.py` | NEW - YouTube Studio scraper |
| `research_feedback.py` | NEW - Feedback loop logic |
| `strategist.py` | NEW - Strategic analysis agent |

---

## Success Criteria

| Metric | Current | Target |
|--------|---------|--------|
| Deep search reliability | Unknown | 100% no crashes |
| Candidates with feedback | 0% | 100% (eventually) |
| VIP accuracy | Unknown | 70%+ hit rate |
| Brief quality | Variable | Consistently useful |
| Daily candidates | ~0-50 | 20-50 qualified |

---

## Dependencies

- Need to test deep search before improving
- Analytics scraping requires YouTube Studio access
- Strategist needs accumulated data

---

*Plan created Feb 17, 2am. Will update as work progresses.*
