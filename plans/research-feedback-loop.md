# Research Feedback Loop — Architecture Plan

**Goal:** Close the loop between research → reaction → upload → performance. Make the researcher smarter over time.

---

## The Problem Today

- Research finds 400 candidates → 20-40 "bangers" per run
- No memory of which channels/titles actually performed
- No ranking — all 7+ scores are equal
- No freshness signals beyond recency
- Manual bottleneck: who picks what to react to?

---

## Phase 1: Source Video Linking (UI + DB)

### What It Does
Every uploaded longform video gets linked back to its source research candidate. This enables performance tracking.

### DB Changes

```sql
-- Add to cm_uploads table (or create new link table)
ALTER TABLE cm_uploads ADD COLUMN source_candidate_id TEXT REFERENCES cm_research_candidates(id);
ALTER TABLE cm_uploads ADD COLUMN source_url TEXT;  -- original YouTube URL
ALTER TABLE cm_uploads ADD COLUMN source_title TEXT;
ALTER TABLE cm_uploads ADD COLUMN source_channel TEXT;

-- Track link method
ALTER TABLE cm_uploads ADD COLUMN source_link_method TEXT;  -- 'manual' | 'hotkey_logger' | 'researcher_ui'
```

### UI Touchpoints

1. **Content Manager → Upload Details Panel**
   - "Link Source" button → opens candidate picker (search by title/channel)
   - Auto-suggest candidates from recent research runs
   - Shows: source title, channel, reaction_potential, brief preview

2. **Hotkey Logger / Recording Queue**
   - When marking a segment as "good take" → auto-link to currently displayed candidate
   - Hotkey marker includes: `source_candidate_id`, `timestamp`
   - On export → link preserved in upload record

3. **Researcher UI → Candidate Actions**
   - "Mark as Reacted" → creates stub upload record with source link
   - For batch sessions: queue multiple candidates, tag recordings with IDs

### Manual vs Auto Linking

| Method | Trigger | Link Type |
|--------|---------|-----------|
| Manual | User clicks "Link Source" in upload panel | `source_link_method = 'manual'` |
| Hotkey Logger | Marker during recording session | `source_link_method = 'hotkey_logger'` |
| Researcher UI | "Mark as Reacted" button | `source_link_method = 'researcher_ui'` |

---

## Phase 2: Performance Tracking Table

### New Table: `cm_performance_signals`

```sql
CREATE TABLE cm_performance_signals (
    id TEXT PRIMARY KEY,
    upload_id TEXT NOT NULL REFERENCES cm_uploads(id),
    source_candidate_id TEXT REFERENCES cm_research_candidates(id),
    
    -- Performance metrics (pulled from YouTube Analytics)
    views_24h INTEGER DEFAULT 0,
    views_7d INTEGER DEFAULT 0,
    views_30d INTEGER DEFAULT 0,
    watch_time_7d REAL DEFAULT 0,        -- hours
    avg_view_duration REAL DEFAULT 0,    -- seconds
    ctr REAL DEFAULT 0,                  -- click-through rate
    engagement_rate REAL DEFAULT 0,      -- likes+comments / views
    
    -- Derived signals
    viral_score REAL DEFAULT 0,          -- composite: velocity + engagement
    is_viral BOOLEAN DEFAULT FALSE,      -- viral_score > threshold
    
    -- Timestamps
    fetched_at TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_perf_upload ON cm_performance_signals(upload_id);
CREATE INDEX idx_perf_candidate ON cm_performance_signals(source_candidate_id);
```

### How It Works

1. **Nightly analytics sync** — pull 24h/7d/30d metrics for all uploads
2. **Calculate viral_score** — formula: `(views_24h * 0.5) + (engagement_rate * 1000) + (watch_time_7d * 0.1)`
3. **Flag viral content** — `is_viral = true` when score > configurable threshold
4. **Feed back to research** — update source candidate's `performance_outcome` field

### Candidate Performance Outcome

Add to `cm_research_candidates`:

```sql
ALTER TABLE cm_research_candidates ADD COLUMN performance_outcome TEXT;  -- 'pending' | 'uploaded' | 'moderate' | 'good' | 'viral' | 'flop'
ALTER TABLE cm_research_candidates ADD COLUMN performance_viral_score REAL;
ALTER TABLE cm_research_candidates ADD COLUMN linked_upload_id TEXT;
```

---

## Phase 3: Channel Reputation Scores

### New Table: `cm_channel_reputation`

```sql
CREATE TABLE cm_channel_reputation (
    id TEXT PRIMARY KEY,
    channel_name TEXT NOT NULL,
    channel_url TEXT UNIQUE,
    
    -- Reputation metrics
    total_sourced INTEGER DEFAULT 0,      -- how many candidates from this channel
    total_uploaded INTEGER DEFAULT 0,     -- how many got reacted to
    total_viral INTEGER DEFAULT 0,        -- how many went viral
    viral_rate REAL DEFAULT 0,            -- total_viral / total_uploaded
    
    -- Weighted reputation (decays over time, recent performance matters more)
    reputation_score REAL DEFAULT 0,      -- 0-100 scale
    reputation_tier TEXT DEFAULT 'new',   -- 'new' | 'unproven' | 'reliable' | 'goldmine' | 'avoid'
    
    -- Last activity
    last_sourced_at TEXT,
    last_performed_at TEXT,
    
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE UNIQUE INDEX idx_channel_url ON cm_channel_reputation(channel_url);
```

### Tier Thresholds

| Tier | Reputation Score | Meaning |
|------|------------------|---------|
| `new` | 0-10 | Never sourced before |
| `unproven` | 10-30 | Sourced, but no performance data yet |
| `reliable` | 30-60 | Consistent moderate performers |
| `goldmine` | 60-85 | High viral rate, prioritize |
| `avoid` | 0-5 | Multiple flops, deprioritize |

### Integration with Research Agent

When scoring candidates:

```python
def apply_channel_reputation(candidate, channel_reputation):
    base_score = candidate['reaction_potential']  # 1-10 from AI
    
    tier = channel_reputation.get('reputation_tier', 'new')
    
    modifiers = {
        'goldmine': +1.5,
        'reliable': +0.5,
        'unproven': 0,
        'new': -0.5,
        'avoid': -2.0,
    }
    
    adjusted_score = base_score + modifiers.get(tier, 0)
    return min(10, max(1, adjusted_score))
```

---

## Phase 4: Trending Detection

### Data Sources

1. **YouTube Trending Page** — daily scrape of /feed/trending (geo-targeted)
2. **Reddit** — r/videos, r/InternetIsBeautiful, pillar-specific subs
3. **Twitter/X** — viral video hashtags, follow list of drama/commentary accounts
4. **Google Trends** — rising search terms in reaction niches

### New Table: `cm_trending_signals`

```sql
CREATE TABLE cm_trending_signals (
    id TEXT PRIMARY KEY,
    signal_type TEXT NOT NULL,           -- 'youtube_trending' | 'reddit_hot' | 'twitter_viral' | 'google_trends'
    signal_source TEXT,                  -- specific subreddit, twitter handle, etc.
    
    -- Content info
    title TEXT,
    url TEXT,
    platform TEXT,
    
    -- Trending metrics
    velocity REAL DEFAULT 0,             -- rate of growth
    peak_rank INTEGER,
    current_rank INTEGER,
    first_seen_at TEXT,
    peak_at TEXT,
    
    -- Link to research candidate (if matched)
    matched_candidate_id TEXT REFERENCES cm_research_candidates(id),
    
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
```

### Pipeline

1. **Daily trending scrape** (6 AM, 12 PM, 6 PM)
2. **Match against candidate bank** — fuzzy title match, URL match
3. **Boost matched candidates** — `trending_boost = +1.5 to reaction_potential`
4. **Alert user** — "5 candidates in your bank are trending NOW"

### Trending Alert Format

```
🔥 TRENDING ALERT

3 candidates in your bank are blowing up:

1. "Ludwig exposes gambling streamer" 
   - Trending #12 on YouTube
   - Your score: 8.2 → NOW 9.7
   - Source: @DramaAlert

2. "Tesla robot malfunction compilation"
   - Reddit r/videos: 15k upvotes in 2h
   - Your score: 7.0 → NOW 8.5

React to these TODAY before the window closes.
```

---

## Phase 5: Smart Scheduling & Pillar Balancing

### The Problem

You don't want 20 drama videos in a row. You want:
- Variety across pillars
- Freshness optimization (trending first)
- Energy management (heavy drama spaced out)

### New Table: `cm_reaction_schedule`

```sql
CREATE TABLE cm_reaction_schedule (
    id TEXT PRIMARY KEY,
    date TEXT NOT NULL,                  -- YYYY-MM-DD
    slot_index INTEGER NOT NULL,         -- 1-30 for daily slots
    
    -- Slot assignment
    candidate_id TEXT REFERENCES cm_research_candidates(id),
    pillar TEXT,                         -- 'drama' | 'tech' | 'finance' | 'absurdity'
    priority_score REAL,                 -- combined: reaction_potential + trending_boost + channel_rep
    
    -- Status
    status TEXT DEFAULT 'scheduled',     -- 'scheduled' | 'reacted' | 'skipped' | 'expired'
    
    -- Time windows
    scheduled_for TEXT,                  -- suggested time slot
    must_react_by TEXT,                  -- deadline (trending = tight, evergreen = loose)
    
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_schedule_date ON cm_reaction_schedule(date);
```

### Scheduling Algorithm

```python
def generate_daily_schedule(candidates, target_count=25):
    """
    Generate balanced schedule from candidate pool.
    """
    # 1. Sort by priority (reaction_potential + trending + channel_rep)
    sorted_candidates = sorted(candidates, key=priority_score, reverse=True)
    
    # 2. Pillar quotas (configurable)
    pillar_quotas = {
        'drama': 8,       # high engagement, but don't overdo it
        'tech': 6,
        'finance': 4,
        'absurdity': 7,   # variety is good
    }
    
    # 3. Fill slots
    schedule = []
    pillar_counts = {p: 0 for p in pillar_quotas}
    
    for c in sorted_candidates:
        pillar = c.get('pillar', 'general')
        if pillar_counts[pillar] >= pillar_quotas.get(pillar, 5):
            continue
        
        slot = {
            'candidate_id': c['id'],
            'pillar': pillar,
            'priority_score': priority_score(c),
            'must_react_by': calculate_deadline(c),  # trending = 24h, evergreen = 7d
        }
        schedule.append(slot)
        pillar_counts[pillar] += 1
        
        if len(schedule) >= target_count:
            break
    
    # 4. Interleave pillars (don't cluster same type)
    schedule = interleave_by_pillar(schedule)
    
    return schedule
```

### Deadline Logic

| Signal Type | Deadline | Reason |
|-------------|----------|--------|
| Trending (YouTube #1-20) | 12 hours | Peak window is short |
| Trending (Reddit hot) | 24 hours | Slightly longer tail |
| VIP channel upload | 48 hours | Fans expect fast reactions |
| Standard candidate | 7 days | Evergreen, no rush |

---

## Phase 6: Manual Selection Workflow (UI)

### Researcher UI Enhancements

**Current:** Candidates list → brief view → manual pick
**Enhanced:** Guided workflow with context

#### New UI Panels

1. **Today's Picks Panel**
   - Shows scheduled candidates for today (from `cm_reaction_schedule`)
   - One-click "Start Reacting" → opens video + starts hotkey logger
   - Progress bar: "12/25 completed"

2. **Trending Now Panel**
   - Live feed of candidates with trending signals
   - Countdown timer to deadline
   - "React Now" urgency indicators

3. **Channel Intelligence Panel**
   - Click any channel name → see:
     - Reputation tier
     - Past sourced videos + performance
     - Recommended: "Always react to this channel" or "Avoid"

4. **Quick Actions**
   - "Mark as Reacted" → logs to schedule, creates upload stub
   - "Skip" → marks candidate as skipped, won't resurface for 7 days
   - "Not a Banger" → downgrades score, improves future filtering

---

## Implementation Order

| Phase | Effort | Impact | Priority |
|-------|--------|--------|----------|
| Phase 1: Source Linking | Medium | High | 🔴 P0 |
| Phase 2: Performance Tracking | Medium | High | 🔴 P0 |
| Phase 3: Channel Reputation | Low | Medium | 🟡 P1 |
| Phase 4: Trending Detection | Medium | High | 🟡 P1 |
| Phase 5: Smart Scheduling | Medium | Medium | 🟢 P2 |
| Phase 6: UI Enhancements | High | High | 🟢 P2 |

**Recommendation:** Start with Phase 1 + 2 together (they're interdependent). You need the link before you can track performance.

---

## Open Questions

1. **What's your viral threshold?** (views in 24h, engagement rate, etc.)
2. **How strict should pillar balancing be?** (hard limits vs soft preferences)
3. **Do you want auto-scheduling or just recommendations?** (I'd recommend the latter — you stay in control)
4. **Which trending sources matter most?** (YouTube, Reddit, Twitter — prioritize by your audience)

---

## Quick Win: Minimal Viable Feedback Loop

If you want to ship something this week:

1. Add `source_candidate_id` to uploads table
2. Add "Link Source" button in upload panel
3. Nightly script: for uploads with source link → pull 24h views → update candidate's `performance_outcome`
4. Display "Past Performance" in researcher UI when same channel appears

This alone will start teaching you which channels are goldmines.
