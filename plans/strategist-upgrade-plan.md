# Strategist Upgrade Implementation Plan

**Last Updated:** February 16, 2026

---

## Current Architecture

```
Research Agent → Briefed Candidates → You → Record → Upload → Analytics → Research Feedback
                              ↓
                        STRATEGIST
                        (makes recommendations)
```

---

## Target Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                         STRATEGIST v2                               │
├─────────────────────────────────────────────────────────────────────┤
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐             │
│  │   Research   │  │   Content    │  │   Timing     │             │
│  │  Strategist  │→ │  Strategist  │→ │  Strategist  │             │
│  │  (what to    │  │  (what to   │  │  (when to    │             │
│  │   find)      │  │   make)      │  │   post)      │             │
│  └──────────────┘  └──────────────┘  └──────────────┘             │
│         ↓                ↓                ↓                         │
│  ┌──────────────────────────────────────────────────────────────┐   │
│  │                    MEMORY SYSTEM                            │   │
│  │  - Episodic (video-level)  - Pillar (category-level)        │   │
│  │  - Temporal (time-level)  - Creator (per-creator)          │   │
│  └──────────────────────────────────────────────────────────────┘   │
│         ↓                                                         │
│  ┌──────────────────────────────────────────────────────────────┐   │
│  │                 A/B TESTING ENGINE                           │   │
│  │  - Title variants  - Thumbnail variants  - Topic variants    │   │
│  └──────────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────────────┐
│                        RESEARCH AGENT                               │
├─────────────────────────────────────────────────────────────────────┤
│  - VIP Channel Monitoring    - Trending Detection                  │
│  - Competitor Tracking      - Content Gap Analysis                │
│  - Emotional Trigger Scan   - Predictive Scoring                  │
└─────────────────────────────────────────────────────────────────────┘
                              ↓
                    BRIEFED CANDIDATES
```

---

## Phase 1: Memory System (Foundation)

### Why First
Everything the strategist learns must be stored. Without memory, every decision is from scratch.

### Database Schema Additions

```sql
-- Strategic Memory: What works for each pillar
CREATE TABLE strategy_memory_pillar (
    pillar TEXT PRIMARY KEY,
    avg_watch_time REAL,
    avg_ctr REAL,
    best_title_pattern TEXT,
    best_thumbnail_pattern TEXT,
    best_post_time TEXT,
    top_emotions TEXT,
    updated_at DATETIME
);

-- Strategic Memory: What works for each creator
CREATE TABLE strategy_memory_creator (
    creator_id TEXT PRIMARY KEY,
    avg_watch_time REAL,
    avg_ctr REAL,
    preferred_topics TEXT,
    style_notes TEXT,
    updated_at DATETIME
);

-- A/B Test Results
CREATE TABLE ab_test_results (
    test_id TEXT PRIMARY KEY,
    test_type TEXT, -- 'title', 'thumbnail', 'topic'
    variants JSON,
    winner TEXT,
    improvement_pct REAL,
    concluded_at DATETIME
);

-- Trend Predictions
CREATE TABLE trend_predictions (
    topic TEXT PRIMARY KEY,
    predicted_peak DATETIME,
    confidence REAL,
    actual_peak DATETIME,
    accuracy_score REAL
);
```

### Implementation

| Task | File | Description |
|------|------|-------------|
| Create memory tables | db.py | Add new tables |
| Memory class | strategist.py | Read/write strategic memory |
| Auto-update | analytics.py | After each upload, update memory |
| Query memory | strategist.py | Before recommending, consult memory |

---

## Phase 2: Research Agent Integration

### Enhanced Research Flow

```
1. SCAN PHASE
   ├── Monitor VIP channels
   ├── Track competitors  
   ├── Detect trending topics (via web search)
   └── Find emotional triggers
   
2. SCORE PHASE
   ├── Viral potential score (0-100)
   ├── Pillar fit score
   ├── Timing score (days until peak)
   ├── Gap score (competition level)
   └── Memory match score (what worked before)
   
3. PRIORITIZE PHASE
   ├── Sort by composite score
   ├── Apply pillar quotas
   └── Feed to strategist
```

### New Research Agent Features

| Feature | Description | Integration |
|---------|-------------|-------------|
| **Competitor Tracking** | Monitor top 10 reaction channels | Research Agent |
| **Trend Prediction** | Predict which topics will peak | Research Agent → Strategist |
| **Content Gap Detection** | Find underserved niches | Research Agent |
| **Emotional Scan** | Detect anger, curiosity, nostalgia | Research Agent |
| **Memory Integration** | Use past performance to filter | Research Agent ↔ Strategist |

### Score Calculation

```python
def calculate_candidate_score(candidate, memory):
    viral_score = (
        views_potential * 0.3 +
        engagement_signals * 0.2 +
        emotional_impact * 0.2 +
        freshness * 0.15 +
        memory_match * 0.15
    )
    
    timing_score = (
        days_until_peak * 0.4 +
        optimal_post_time_match * 0.3 +
        weekend_bonus * 0.2 +
        trending_acceleration * 0.1
    )
    
    gap_score = (
        1 - competition_density +
        audience_demand -
        supply_gap
    )
    
    return viral_score * 0.4 + timing_score * 0.35 + gap_score * 0.25
```

---

## Phase 3: Multi-Agent Strategist

### Agent Definitions

#### 1. Research Strategist
**Role:** Decides what the research agent should find

```
Input: Memory + Trends + Competitors
Output: Research queries + Priority weights

Example:
- "Find 10 videos about crypto drama"
- "Priority: high urgency, emotional=anger"
```

#### 2. Content Strategist  
**Role:** Decides what to make from briefed candidates

```
Input: Briefed candidates + Memory + Pillar rules
Output: Approved content + format + angle

Example:
- "React to 'X' from angle 'Y'"
- "Target: 15 min, drama focus"
```

#### 3. Timing Strategist
**Role:** Decides when to post for maximum reach

```
Input: Video + Audience + Historical + Trends
Output: Scheduled upload time

Example:
- "Post Saturday 2PM EST"
- "Wait for trend peak in 2 days"
```

#### 4. Thumbnail Strategist
**Role:** Decides what thumbnail will work

```
Input: Video + Memory + A/B history
Output: Thumbnail prompt + 3 variants

Example:
- "3 thumbnails: shocked face, text overlay, collage"
```

#### 5. Title Strategist
**Role:** Decides what title will work

```
Input: Video + Memory + A/B history + Trends
Output: 5 title variants

Example:
- "I Can't BELIEVE What He Did (Not Clickbait)"
- "This Is Why We Can't Have Nice Things"
```

### Implementation

```python
class MultiAgentStrategist:
    def __init__(self):
        self.agents = {
            'research': ResearchStrategist(),
            'content': ContentStrategist(),
            'timing': TimingStrategist(),
            'thumbnail': ThumbnailStrategist(),
            'title': TitleStrategist()
        }
        self.memory = StrategyMemory()
    
    def recommend(self, context):
        # Research strategist sets priorities
        research_plan = self.agents['research'].plan(context, self.memory)
        
        # Content strategist approves candidates
        content_plan = self.agents['content'].approve(
            research_results, 
            self.memory
        )
        
        # Timing strategist schedules
        timing_plan = self.agents['timing'].schedule(
            content_plan,
            self.memory
        )
        
        # Thumbnail + Title for each
        for item in content_plan:
            item['thumbnails'] = self.agents['thumbnail'].generate(item)
            item['titles'] = self.agents['title'].generate(item)
        
        return content_plan
```

---

## Phase 4: A/B Testing Engine

### Test Types

| Test | Variants | Success Metric |
|------|----------|----------------|
| Title | 3-5 per video | CTR |
| Thumbnail | 3 per video | CTR |
| Post Time | 2-3 times | Watch time |
| Topic Angle | 2-3 angles | Engagement |

### Flow

```
1. Upload with variants (not visible to audience)
2. Track performance for 48 hours
3. Select winner
4. Update memory with winner pattern
5. Apply to future recommendations
```

### Implementation

```python
class ABTestingEngine:
    def create_test(self, content_id, test_type, variants):
        # Store variants
        # Set up tracking
        
    def record_impression(self, test_id, variant_id):
        # Track which variant user saw
        
    def record_engagement(self, test_id, variant_id, metrics):
        # Track watch time, CTR, etc.
        
    def conclude_test(self, test_id):
        # Calculate winner
        # Update memory
        # Return winner
```

---

## Phase 5: Competitor Intelligence

### Tracking List

```python
COMPETITORS = {
    'reaction': [
        'NerdCity',
        'Danny Gonzalez', 
        'Kurtis Conner',
        'Biboo Tech',
        'Mmrva',
        # Add top 20
    ],
    'gaming': [
        'xQc',
        'Ludwig',
        'Mizkif',
    ]
}
```

### Monitoring

| Metric | Source |
|--------|--------|
| Upload frequency | YouTube API |
| Topics covered | Transcript analysis |
| Performance | Social Blade API |
| Trending topics | Web search |

### Alerts

```
competitor_alert = {
    'type': 'competitor_upload',
    'channel': 'NerdCity',
    'topic': 'crypto scam',
    'time_since_upload': '2 hours',
    'recommendation': 'React within 24 hours'
}
```

---

## Phase 6: Predictive Trends

### Trend Scoring

```python
def predict_trend_score(topic):
    # Social buzz (Twitter, Reddit)
    buzz = get_social_buzz(topic)
    
    # Search growth
    growth = get_search_growth(topic)
    
    # Competitor activity
    activity = get_competitor_mentions(topic)
    
    # Recency
    recency = time_since_peak(topic)
    
    score = (
        buzz * 0.3 +
        growth * 0.3 +
        activity * 0.25 +
        recency * 0.15
    )
    
    return {
        'score': score,
        'peak_in_days': predict_days_until_peak(topic),
        'confidence': calculate_confidence(topic),
        'action': 'POST_NOW' if score > 0.8 else 'WATCH'
    }
```

---

## Integration with Current System

### Files to Modify

| File | Changes |
|------|---------|
| `core/content_manager/db.py` | Add memory tables |
| `core/content_manager/strategist.py` | Multi-agent, memory, A/B |
| `core/content_manager/research_agent.py` | Enhanced scoring, competitor |
| `core/content_manager/analytics.py` | Auto-memory update |
| `core/content_manager/cm_api.py` | New API endpoints |

### New Files

| File | Purpose |
|------|---------|
| `core/content_manager/strategist/memory.py` | Memory system |
| `core/content_manager/strategist/agents.py` | Agent definitions |
| `core/content_manager/strategist/ab_testing.py` | A/B engine |
| `core/content_manager/strategist/competitors.py` | Competitor tracking |
| `core/content_manager/strategist/trends.py` | Trend prediction |

### API Endpoints (New)

```
GET  /api/strategist/memory/pillar/{name}
GET  /api/strategist/memory/creator/{id}
POST /api/strategist/ab/create
GET  /api/strategist/ab/{test_id}/results
GET  /api/strategist/competitors/alerts
GET  /api/strategist/trends/predictions
POST /api/strategist/recommend
```

---

## Implementation Order

### Sprint 1: Foundation (Week 1-2)
- [ ] Add memory tables to DB
- [ ] Implement basic memory class
- [ ] Hook analytics → memory update
- [ ] Test memory read/write

### Sprint 2: Research Integration (Week 3-4)
- [ ] Add scoring to research agent
- [ ] Add memory lookup in research
- [ ] Add pillar quotas
- [ ] Test research → memory flow

### Sprint 3: Multi-Agent (Week 5-6)
- [ ] Implement ResearchStrategist
- [ ] Implement ContentStrategist
- [ ] Implement TimingStrategist
- [ ] Connect to pipeline

### Sprint 4: A/B Testing (Week 7-8)
- [ ] Implement ABTestingEngine
- [ ] Add variant tracking
- [ ] Auto-conclude tests
- [ ] Update memory from results

### Sprint 5: Intelligence (Week 9-10)
- [ ] Add competitor tracking
- [ ] Add trend prediction
- [ ] Add alerts
- [ ] Full integration test

---

## Testing

### Unit Tests
- Memory read/write
- Score calculation
- Agent decision logic
- A/B variant selection

### Integration Tests
- Research → Strategist flow
- Analytics → Memory flow
- Full recommendation pipeline

### Performance Tests
- 1000 candidates scoring < 10 seconds
- Memory queries < 100ms
- A/B test conclusion < 1 minute

---

## Success Metrics

| Metric | Target |
|--------|--------|
| Watch time improvement | +20% |
| CTR improvement | +15% |
| Research → Approval rate | +30% |
| Memory hit rate | >80% |
| A/B test accuracy | >70% |

---

*Implementation plan complete. Ready to execute.*
