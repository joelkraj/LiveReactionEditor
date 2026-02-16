# LiveReactionEditor v3 — Product Roadmap

*Last updated: Feb 16, 2026*

---

## The Vision

**One person. 20+ channels. Minimal friction.**

Wake up → 20+ qualified longform candidates → Approve → React 2-3 hours → Drop in folder → System handles everything else.

Longform + shorts. YouTube + TikTok + Instagram. Research learns. Editing improves. All automated.

---

## The Two Core Workflows

### Workflow A: Longform Reaction Pipeline

```
MORNING                          RECORDING SESSION                    PROCESSING
┌─────────────────┐              ┌─────────────────┐              ┌─────────────────┐
│  20+ qualified  │   Approve    │  React 2-3 hrs  │   Drop file  │  Auto-split     │
│  candidates     │ ──────────▶  │  + hotkey logger│ ──────────▶  │  Auto-edit      │
│  from researcher│              │  in OBS         │              │  Gen metadata   │
└─────────────────┘              └─────────────────┘              └────────┬────────┘
                                                                      │
         ┌────────────────────────────────────────────────────────────┘
         ▼
    CONTENT MANAGER                          UPLOAD
    ┌─────────────────┐              ┌─────────────────┐
    │ Schedule across │   Queue      │ Playwright      │
    │ 20 channels     │ ──────────▶  │ uploads to      │
    │ Gen thumbnails  │              │ YouTube Studio  │
    │ Gen metadata    │              └─────────────────┘
    └─────────────────┘
```

**Variations:**
- **Normal flow:** Research finds candidates → you react
- **One-off flow:** You find a video manually → react → same pipeline
- **Both hit the same folder → same processing**

### Workflow B: Shorts Factory Pipeline

```
RECORDING SESSION                           PROCESSING
┌─────────────────────────────────┐         ┌─────────────────┐
│ Browse internet (TikTok, YT,    │         │ Auto-split by   │
│ Instagram, Twitter)             │         │ markers         │
│                                 │  Drop   │ Auto-edit       │
│ Hotkey logger marks:            │ ──────▶ │ Animated caps   │
│  - START (new short begins)     │ file    │ Vertical crop   │
│  - STOP (end of reaction)       │         │ Gen metadata    │
│  - SKIP (not good)              │         └────────┬────────┘
└─────────────────────────────────┘                  │
                                                     ▼
                                            CONTENT MANAGER
                                            ┌─────────────────┐
                                            │ Schedule shorts │
                                            │ across channels │
                                            │ Cross-post to:  │
                                            │  → TikTok       │
                                            │  → Instagram    │
                                            └─────────────────┘
```

**Key difference:** You're not reacting to one long video. You're browsing short-form content, marking reactions as you go. One recording session = many shorts.

---

## What's Built (Foundation)

| Feature | Status | Notes |
|---------|--------|-------|
| **Live AI Chat** | ✅ Complete | OBS overlay, streaming generation |
| **Auto Editor (Long-form)** | ✅ Complete | Silence cuts + zooms |
| **Shorts Factory** | ✅ Complete | Animated captions, vertical crop |
| **Audio Capture + Whisper** | ✅ Complete | Real-time transcription |
| **Research Agent (VIP)** | ✅ Complete | Polls trusted channels |
| **Research Agent (Deep)** | 🟡 Just Fixed | Keyword search, strict filtering |
| **Content Manager DB** | ✅ Complete | Accounts, candidates, scheduling |
| **Tauri v2 App** | ✅ Complete | Desktop UI |
| **YouTube Upload (Playwright)** | ✅ Complete | Studio automation |

---

## Phase 1: Hardening the Researcher

**Goal:** Wake up to 20+ qualified longform candidates, every day

### 1.1 Current State
- VIP polling: ✅ Works
- Deep search: 🟡 Just fixed bugs, needs testing/tuning
- Briefs: 🟡 Generates, but quality varies

### 1.2 Improvements Needed

| Area | Current | Target |
|------|---------|--------|
| VIP list | Manual curation | Auto-discover from performance |
| Deep search queries | Static keywords | Learn from winners |
| Filtering | Basic thresholds | Smarter qualification |
| False positives | Some slip through | Tighter gates |
| Briefs | Generic summaries | Channel-specific angles |

### 1.3 New Data Sources to Explore

| Source | Value | Effort |
|--------|-------|--------|
| **Reddit** | Trending topics, viral moments | Medium |
| **Twitter/X** | Breaking drama, hot takes | Medium |
| **Discord** | Community buzz, niche topics | Medium |
| **TikTok trending** | What's going viral now | Hard |
| **YouTube trending** | Mainstream viral content | Easy |

### 1.4 Shared Memory System

**Problem:** Researcher doesn't learn. Same bad sources slip through. Same good sources underutilized.

**Solution:** Persistent memory across sessions:

```
┌─────────────────────────────────────────────────┐
│              SHARED MEMORY SYSTEM               │
├─────────────────────────────────────────────────┤
│                                                 │
│  PERFORMANCE DATA                               │
│  ┌─────────────────────────────────────────┐   │
│  │ Channel A: 12 videos, avg 45K views     │   │
│  │ Channel B: 8 videos, avg 120K views ★   │   │
│  │ Topic "streamer drama": 80% hit rate    │   │
│  │ Topic "tech review": 30% hit rate       │   │
│  └─────────────────────────────────────────┘   │
│                                                 │
│  LEARNED RULES                                  │
│  ┌─────────────────────────────────────────┐   │
│  │ "Avoid reaction channels" (low ROI)     │   │
│  │ "Boost MrBeast-adjacent" (high CTR)     │   │
│  │ "Skip anything <5min" (too short)       │   │
│  │ "Prefer 10-20min sweet spot"            │   │
│  └─────────────────────────────────────────┘   │
│                                                 │
│  STRATEGIST INSIGHTS                            │
│  ┌─────────────────────────────────────────┐   │
│  │ Weekly: "Drama content is trending up"  │   │
│  │ Alert: "Channel X posted, high priority"│   │
│  │ Suggestion: "Try more absurdity pillar" │   │
│  └─────────────────────────────────────────┘   │
│                                                 │
└─────────────────────────────────────────────────┘
```

**Implementation:**
- `cm_research_feedback` table already exists
- Need: Performance → scoring feedback loop
- Need: Periodic "strategist" analysis (LLM summarizes what's working)
- Need: VIP channel reputation scores

---

## Phase 2: Recording → Content Pipeline

**Goal:** Drop a file, get edit-ready segments

### 2.1 Hotkey Logger (Longform)

Current state: Basic implementation exists

**Needed markers:**
| Marker | Meaning |
|--------|---------|
| `START [candidate_id]` | Beginning of a reaction |
| `END` | End of reaction (or natural end) |
| `SKIP` | Abandon this one, move to next |
| `REDO` | Re-record this reaction |
| `HIGHLIGHT` | Mark for shorts extraction |

**Output:** Session log with timestamps

### 2.2 Hotkey Logger (Shorts Factory)

Different use case — browsing internet, marking reactions:

| Marker | Meaning |
|--------|---------|
| `START [source_url]` | New short begins (optionally log source) |
| `STOP` | End of this short |
| `SKIP` | Not good, discard |
| `GOLD` | This one's a banger, prioritize |

### 2.3 Watched Folder Processing

```
FILE DROPPED
    │
    ▼
┌─────────────────┐
│ Detect new file │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ Find session log│ (by timestamp/filename matching)
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ Parse markers   │
│ Split video     │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ For each segment│
│  - Auto-edit    │
│  - Extract audio│
│  - Gen thumbnail│
│  - Link to src  │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ Queue in        │
│ Content Manager │
└─────────────────┘
```

---

## Phase 3: Content Manager Intelligence

**Goal:** System decides what posts where, when, with what metadata

### 3.1 Scheduling Logic

Current: Basic per-channel caps

**Needed:**
- Topic → channel matching (drama to drama channel)
- Time slot optimization (post when audience is active)
- Spread across channels (don't post same topic to all)
- Avoid cannibalization (similar content same day)
- Jitter/randomization (look natural)

### 3.2 Metadata Generation

| Item | Source | Method |
|------|--------|--------|
| **Title** | Transcript + candidate brief | LLM generates 3 options, pick best |
| **Description** | Brief + chapters | Template + transcript summary |
| **Tags** | Topic + content type | Classification + trending tags |
| **Thumbnail** | Key frames + text overlay | AI selection + template overlay |

### 3.3 Thumbnail Pipeline

Options:
1. **AI-generated** — Use key frame + text overlay template
2. **Frame selection** — Pick best reaction face + add text
3. **Hybrid** — AI suggests, human approves

---

## Phase 4: Upload Automation

**Goal:** Reliable, hands-off uploads to all platforms

### 4.1 YouTube (Current)

Playwright-based, working. Needs:
- [ ] Better error handling (session expiry, captchas)
- [ ] Retry logic with backoff
- [ ] Batch upload mode
- [ ] Progress tracking

### 4.2 TikTok (Not Started)

- Browser automation (harder anti-bot)
- Or: TikTok API (limited, apply for access)
- Or: Scheduled posts via Business Center

### 4.3 Instagram Reels (Not Started)

- Meta API (need Business account)
- Or: Browser automation (very hard)
- Or: Scheduled via Meta Business Suite

---

## Phase 5: Analytics Feedback Loop

**Goal:** Research improves from performance data

### 5.1 YouTube Analytics Scraping

Scrape from YouTube Studio:
- Views, CTR, retention, watch time
- Per-video + per-channel metrics
- Store in `cm_analytics` table

### 5.2 Feedback Signals

| Signal | How it affects research |
|--------|------------------------|
| High views | Boost similar sources, topics |
| High CTR | Thumbnail/title formula worked |
| High retention | Content quality was good |
| Low views | Deprioritize similar content |
| Viral spike | Alert, boost source priority |

### 5.3 Strategist Analysis

Weekly LLM analysis:
```
PAST 7 DAYS PERFORMANCE:
- Top 3 videos: [titles] (why they worked)
- Bottom 3 videos: [titles] (why they didn't)
- Best performing topics: drama, tech fails
- Underperforming: finance content
- VIP channels worth boosting: [channels]
- New channel discoveries: [channels]
- Recommendations: [specific actions]
```

---

## Phase 6: Longform Editing Improvements

**Current:** Silence cuts + progressive zoom

**Possible improvements:**

| Idea | Value | Effort |
|------|-------|--------|
| **Caption overlays** | High engagement | Medium |
| **J-cuts** | Professional feel | Low |
| **Audio crossfades** | No hard cuts | Low |
| **Energy-matched zoom** | More dynamic | Medium |
| **Face tracking** | Better framing | Medium |
| **Emotion-based cuts** | Keep energy high | Hard |

**Question:** The current editor produces "good enough" content. How much improvement is worth the effort?

---

## Phase 7: Shorts Research

**Problem:** How do we qualify shorts candidates? Different from longform.

**Options:**

1. **Don't research shorts** — Just use Shorts Factory (browse + react)
2. **VIP polling for shorts** — Poll channels that post shorts
3. **Trending aggregation** — Scrape TikTok/Shorts trending
4. **Manual queue** — You curate a list, system tracks

**Open question:** Is shorts research even needed, or is the browse-react workflow sufficient?

---

## Phase 8: Telegram Bot

**Goal:** Control the factory from anywhere

### Commands

| Command | Action |
|---------|--------|
| `/status` | Pipeline health, queue counts, today's uploads |
| `/research` | Trigger VIP poll or deep search |
| `/candidates` | View pending candidates (with approve buttons) |
| `/approve [id]` | Approve a candidate |
| `/reject [id]` | Reject + blacklist |
| `/queue` | View upload queue |
| `/pause` | Pause all uploads |
| `/resume` | Resume uploads |

### Notifications

- Research complete (X candidates found)
- Upload success/failure
- Viral video alert (views spiking)
- Daily summary

---

## Priority Order

Based on your workflow:

1. **Refine researcher** — This is the input. Must be solid.
2. **Build shared memory** — Researcher gets smarter over time
3. **Watched folder + auto-split** — Unblocks the recording workflow
4. **Metadata + thumbnail generation** — Reduces manual work
5. **Analytics scraping** — Enables feedback loop
6. **Playwright hardening** — Reliable uploads at scale
7. **TikTok/Instagram** — Cross-posting
8. **Telegram bot** — Remote control
9. **Longform editing improvements** — Polish

---

## The Bigger Vision: Fully Automated Online Brand

**Your face everywhere. Guaranteed output.**

| Platform | Count | Content |
|----------|-------|---------|
| YouTube | 20 channels | Longform + shorts |
| TikTok | 20 accounts | Shorts |
| Instagram | 20 accounts | Reels |
| X (Twitter) | 1+ accounts | Tweets, retweets, commentary |

**Daily output (on a bad day):**
- 20+ longform videos
- 100+ shorts
- Cross-posted everywhere
- X commentary to drive traffic

**The circle is complete when:**
1. Researcher finds content
2. You react
3. System edits, generates metadata, thumbnails
4. Uploads to YouTube/TikTok/Instagram
5. X account posts, retweets, comments
6. Analytics feed back to researcher
7. Strategist messages you: "This is trending, go react NOW"

---

## Decisions Made

### 1. Shorts Research
**Decision:** Browse-react workflow is sufficient. Solving shorts discovery is last priority.

The Shorts Factory workflow (browse internet, mark reactions with hotkeys) works well. Shorts are hard to vet programmatically anyway.

### 2. Longform Editing Improvements
**Current problem:** Zooms feel robotic, not hand-edited.

**Wanted:**
- **Animated captions** at high-intensity webcam moments
- **Better zoom flow** — more organic, less mechanical
- Maybe: energy-matched zoom timing (faster during hype, slower during calm)

**Low priority but desired:** Caption overlays would be high-impact for engagement.

### 3. New Data Sources (X/Reddit/Discord)
**Decision:** Not priority for now. Focus on refining what exists first.

**Future vision:**
- Monitor everything ("heartbeat for the internet")
- Researcher + Strategist agents can proactively message on Telegram
- Example: *"This drama is going crazy on X. 50K tweets in last hour. Let's make a reaction video to these tweets."*
- You go react to a few tweets → becomes a short

This requires:
- X/Reddit/Discord monitoring infrastructure
- Agent communication system
- Proactive alerting

### 4. TikTok/Instagram Cross-Posting
**Decision:** Need to figure out — either Playwright automation or third-party API.

### 5. X (Twitter) Automation
**Decision:** This is part of the vision. Would complete the circle.

**Wanted:**
- Automated tweets
- Retweets of relevant content
- Automated commenting/replies
- Cross-promote YouTube uploads
- Drive traffic to channels

**Challenge:** X has aggressive anti-bot. Options:
- Official API (limited, expensive for write access)
- Playwright automation (risky, could get banned)
- Third-party scheduling tools (Buffer, Hootsuite APIs)

---

## Revised Priority Order

Based on decisions:

1. **Refine researcher** — Must work reliably first
2. **Shared memory system** — Researcher + strategist learn from performance
3. **Watched folder + auto-split** — Unblocks recording workflow
4. **Metadata + thumbnails** — Reduces manual work
5. **Analytics scraping** — Enables feedback loop
6. **Playwright hardening (YouTube)** — Reliable uploads at scale
7. **TikTok/Instagram cross-posting** — Figure out method, implement
8. **Telegram bot + agent messaging** — Researcher can message you proactively
9. **X automation** — Complete the brand presence
10. **Longform editing polish** — Animated captions, organic zooms
11. **Internet monitoring** — X/Reddit/Discord heartbeat
12. **Shorts research** — If we ever solve it

---

*This document reflects the actual product vision. Update as we learn.*
