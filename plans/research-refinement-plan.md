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

**Goal:** Turn the strategist into a proactive weekly advisor that summarizes performance and suggests actions.

---

#### What Already Exists

- `core/content_manager/strategist.py` — already has:
  - Full system state access (inventory, accounts, analytics, schedule)
  - Conversation history & long-term memory (`StrategyMemory`)
  - Action execution via ```action blocks (schedule, upload, classify, etc.)
  - Chat interface (`cm_api.py chat`)
  - Memory storage (`cm_strategist_memories` table)

---

#### What's Missing (Phase F)

**1. Weekly Performance Report (cron-triggered)**

```
Trigger: Every Sunday at 6pm or manual via /strategist report
Output: Rich text summary pushed to Telegram
```

Report includes:
- Total candidates discovered this week
- Candidates approved & uploaded
- Views/performance by channel
- Top performing source channels (by actual video performance)
- Worst performing sources
- Hit rate trends

**2. Trend Detection Engine**

```
Runs: Daily (background)
Output: Stored in cm_strategist_insights
```

Detects:
- Which pillar/queries producing most winners
- Rising topics (keywords appearing in high-scoring candidates)
- Declining VIP channels (hit rate dropping)
- New outlier channels worth VIP consideration

**3. Proactive Suggestion System**

```
Trigger: When insight confidence > 80%
Output: Telegram alert + stored in DB
```

Examples:
- "Ludwig hit rate up 20% this week — consider adding to VIP poll"
- "Tech pillar candidates underperforming — try new queries?"
- "No shorts uploaded in 3 days — schedule gap detected"

**4. Telegram Push Integration**

```
Current: strategist.py is reactive ( Joel messages it)
Needed: strategist MESSAGE JOEL proactively
```

- Add `strategist.notify()` method
- Uses existing Telegram bot (telegram_bot_api.py)
- Priority levels: info, suggestion, alert, urgent

---

#### Data Sources for Analysis

| Source | Table | What's Available |
|--------|-------|------------------|
| Candidates | cm_research_candidates | 100s/day, scores, pillar |
| Feedback | cm_research_feedback | approved/rejected, notes |
| Analytics | cm_analytics | views, CTR, retention |
| Sources | cm_vip_source_channels | hit rates (to build) |
| Schedule | cm_schedule | planned uploads |

---

#### Implementation Steps

**Step F1: Build the weekly report generator**
```
File: core/content_manager/strategist_weekly.py (new)
- Query all data sources for week
- Build context prompt for LLM
- Generate structured report
- Store in cm_strategist_reports
```

**Step F2: Add trend detection**
```
File: core/content_manager/strategist_trends.py (new)
- Daily scan of candidates + analytics
- Keyword extraction from top performers
- VIP channel hit rate tracking
- Store insights in cm_strategist_insights
```

**Step F3: Cron job for weekly report**
```
Job: strategist_weekly
Schedule: Sunday 18:00 or manual
Action: Generate + push to Telegram
```

**Step F4: Proactive alerts**
```
Job: strategist_check
Schedule: Daily 09:00
Action: Run trend detection, push if confidence > 80%
```

**Step F5: Enhance strategist prompt**
```
File: core/content_manager/strategist.py (modify SYSTEM_PROMPT)
Add: Access to weekly reports, trends, insights
Add: "You proactively alert the human when..."
```

---

#### Example Weekly Report

```
📊 WEEKLY PERFORMANCE — Feb 9-16

📈 DISCOVERY
• Candidates found: 847
• Approved: 23 (2.7%)
• Uploaded: 18

📺 CHANNEL PERFORMANCE
• bodaActual: 12 uploads, 12.2K views avg
• bodaActually: 6 uploads, 0 views (new)

🏆 TOP SOURCES (by actual performance)
1. Ludwig — 3 winners, 89% retention avg
2. Druski — 2 winners, 72% retention avg
3. MorePegasus — 2 winners, 65% retention avg

⚠️ NEEDS ATTENTION
• Tech pillar: 0 approvals this week (was 3 last week)
• MrBeast channels: 0% hit rate, recommend removing from VIP
• crypto scam queries: 5 candidates, 0 approved

💡 SUGGESTIONS
1. Add Ludwig to more pillars (high ROI)
2. Refresh tech pillar queries — trending away
3. Remove MrBeast from VIP poll (waste of quota)

🤖 PREDICTION
Based on trends, expect 15-20 candidates next week.
Crypto + drama will dominate.
```

---

#### Files to Modify/Create

| File | Purpose |
|------|---------|
| `strategist.py` | Add proactive methods, enhance prompts |
| `strategist_weekly.py` | NEW — Weekly report generator |
| `strategist_trends.py` | NEW — Trend detection engine |
| `strategist_notify.py` | NEW — Telegram push wrapper |
| `cm_api.py` | Add `strategist_report`, `strategist_trends` commands |
| cron jobs | Add `strategist_weekly`, `strategist_check` |

---

#### Success Criteria

| Metric | Current | Target |
|--------|---------|--------|
| Weekly reports | 0 | 1/week |
| Trend insights | 0 | 5/week |
| Proactive alerts | 0 | 2-3/week |
| Strategist usage | Reactive only | Proactive 20% |

---

#### Example Commands

```bash
# Get weekly report
python cm_api.py chat --message "give me a weekly performance report"

# Run trend detection
python cm_api.py strategist_trends

# View stored insights
python cm_api.py strategist_insights

# Manual weekly trigger
python cm_api.py strategist_weekly
```

---

*Phase F builds on: Phases A-D (needs data from feedback loop + analytics)*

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
