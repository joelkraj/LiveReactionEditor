# LRE v3 System Audit Report

**Date:** February 16, 2026  
**Status:** Complete  
**Auditor:** Bob

---

## 1. Database Overview

### Tables (26 total)
- Core: `cm_content`, `cm_accounts`, `cm_upload_jobs`, `cm_analytics`
- Research: `cm_research_candidates`, `cm_research_runs`, `cm_research_feedback`, `cm_research_blacklist`
- Shorts Factory: `sf_sessions`, `sf_clips`, `sf_batch_jobs`, `sf_processed_files`
- Support: `cm_vip_source_channels`, `cm_source_mappings`, `cm_schedule_rules`, `cm_notifications`, etc.

### Database Size
- Location: `C:\Users\Yeyian PC\Videos\ContentBot\lre.db`

---

## 2. Content Statistics

### Content (cm_content)
| Type | Count |
|------|-------|
| longform | 0 |
| short | 5 |
| **Total** | **5** |

| Status | Count |
|--------|-------|
| uploaded | 5 |
| draft | 0 |
| recording | 0 |
| recorded | 0 |
| editing | 0 |
| published | 0 |

**FINDING:** No longform content in DB. 5 shorts uploaded. This seems incomplete — recordings should populate this table.

---

## 3. Research Pipeline

### Candidates (cm_research_candidates)
| Status | Count |
|--------|-------|
| briefed | 72 |
| approved | 4 |
| discovered | 226 |
| queued | 2 |
| rejected | 0 |
| **Total** | **304** |

### Candidates by Category (briefed/approved)
| Category | Count |
|----------|-------|
| None (NULL) | **35** ⚠️ |
| vip | 29 |
| finance | 6 |
| drama | 5 |
| politics | 1 |

**FINDINGS:**
1. **⚠️ 35 candidates (33%) have NULL category** — pillar not being stored properly
2. VIP candidates lead at 29 (34%)
3. Finance + drama + politics = only 12 from flat search

### Research Runs
- Total runs: 48
- Most runs are longform mode

### Vibe Check Thresholds (research_agent.py)
```
VIBE_CHECK_PROMOTE = 7   # Score >= 7 → auto-promote to 'briefed'
VIBE_CHECK_REJECT = 6    # Score < 6 → auto-delete
VIBE_CHECK_BATCH = 400    # Max candidates sent to Gemini Pro
```

### Search Queries (config/research_queries.yaml)
8 pillars configured:
1. **drama** (72h) — 15 queries (added TikTok queries)
2. **politics** (48h) — 10 queries
3. **finance** (168h) — 10 queries
4. **tech** (168h) — 10 queries
5. **documentary** (336h) — 8 queries
6. **viral** (72h) — 10 queries
7. **gaming** (168h) — 8 queries
8. **commentary** (168h) — 8 queries

**Total: 79 queries**

---

## 4. VIP Source Channels

### Statistics
- **Total VIPs:** 43
- **Source mappings:** 2 (Corey Eyrings → 03dbe07e, voidzilla → e8aa55bc)

### Top Performing VIPs (by hit_count)
| Channel | Hits | Discovered Via |
|---------|------|---------------|
| Tommy G | 5 | @agent00everything |
| fern | 5 | @agent00everything |
| Druski | 5 | @agent00everything |
| voidzilla | 5 | @AsmonTV |
| Subbotwatch | 5 | @iNabber |
| MrBeast | 4 | @agent00everything |
| Austen Alexander | 4 | @JoeBartolozzi |

### Recently Added (Manual)
- No Life Shaq, Danny Gonzalez, DangMattSmith, CineDesi, OUR STUPID REACTIONS, xQc, Asmongold TV, Caylus, James Marriott

---

## 5. Accounts

### Connected Accounts
| Name | Platform | Status | Daily Cap |
|------|----------|--------|-----------|
| bodaActual | youtube | connected | 4 |
| bodaActually | youtube | connected | 4 |

**FINDING:** Only 2 YouTube accounts connected. Target is 20 channels.

---

## 6. Upload Pipeline

### Upload Jobs (cm_upload_jobs)
| Status | Count |
|--------|-------|
| pending | 0 |
| uploading | 0 |
| completed | 0 |
| failed | 0 |

**FINDING:** No upload jobs in queue. This aligns with 0 content in pipeline.

### Upload Adapter (youtube.py)
- Playwright-based automation
- 14 steps: navigate → check_login → attach_file → fill_title → fill_description → set_thumbnail → etc.
- Resume capability from last successful step
- No explicit shorts flag — relies on YouTube detecting duration <60s

---

## 7. Shorts Factory

### Components
- `hotkey_logger.py` — Marks start/end with keys 1/2
- `watcher.py` — Watches inbox for new videos
- `clip_detector.py` — Finds clips based on markers + audio
- `compositor.py` — Edits clips with webcam overlay
- `transcriber.py` + `subtitle_engine.py` — Captions

### Output Format
- 9:16 vertical (1080x1920)
- Webcam overlay at top ~35%
- Desktop cropped to fill background

### Tauri App UI
- `ShortsFactoryView.tsx` — Main UI
- `shortsFactoryStore.ts` — State management

---

## 8. Classifier

### Input
- Video frames + audio (shorts)
- Video frames + transcript (longform)

### Output
```json
{
  "topic": "gaming|drama|sports|political|finance|comedy|cringe|wholesome|music|news|other",
  "energy": 1-5,
  "virality": 1-10,
  "tags": ["tag1", ...],
  "time_sensitive": true|false,
  "summary": "1-2 sentence summary",
  "on_screen_text": "important text visible"
}
```

### Model
- Primary: Gemini 3 Flash Preview
- Fallback: OpenRouter (Claude 4.5 Sonnet)

---

## 9. Blacklist

### Statistics
- **Total entries:** 4,837
- **Purpose:** Filter out reaction channels (Ludwig, Joe Bart, Atrioc, etc.)

### Sample Entries
| Source Channel | Reason |
|----------------|--------|
| ludwig | Alt account |
| ludwig vods | Alt account |
| joe bart | Alt account |
| atrioc | Alt account |

---

## 10. Configuration

### Research Settings (config.defaults.yaml)
```yaml
research:
  longform:
    daily_target: 20
    min_duration_seconds: 240
    max_duration_seconds: 720
    min_outlier_multiplier: 3.0
  shorts:
    daily_target: 100
    min_views: 500000
    max_age_hours: 48
    skip_llm: true
```

### AI Models
| Task | Primary | Fallback |
|------|---------|----------|
| strategy | gemini-3-pro-preview | claude-opus |
| multimodal | gemini-3-flash-preview | claude-sonnet |
| routine | gemini-2.5-flash-lite | google/gemini-2.5-flash-lite |
| image_gen | gemini-2.5-flash-image | — |

---

## 11. Findings Summary

### Critical Issues
1. **⚠️ 35 candidates (33%) have NULL category** — pillar not being stored in candidates
2. **⚠️ Only 2 accounts connected** — target is 20 channels
3. **⚠️ No longform content in cm_content** — recordings not populating DB

### Observations
1. VIP channels are performing well (5 hits each for top channels)
2. Vibe check threshold at 7+ is strict
3. Blacklist has 4,837 entries (mostly reaction channel filters)
4. Shorts factory is fully built with hotkey system
5. Classifier uses Gemini with OpenRouter fallback

### Data Gaps
1. No upload jobs in queue
2. No research feedback entries
3. Source mappings only 2 (need more for 20 accounts)
4. Candidates without category = data quality issue

### What's Working
1. VIP polling system
2. Research run execution
3. Shorts factory components
4. Classifier pipeline
5. Blacklist filtering

---

## 12. Recommendations

1. **Fix NULL category bug** — ensure category stored on all candidates
2. **Add more accounts** — only 2 of 20 target
3. **Populate cm_content** — recordings should appear in DB
4. **Expand source mappings** — for smart routing to 20 accounts
5. **Lower vibe threshold to 6** — increase candidate flow
6. **Add research feedback** — track what performs well

---

---

## 13. Frontend (Tauri App)

### Views (lre-app/src/views/)
| View | Purpose |
|------|---------|
| DashboardView.tsx | Main dashboard |
| ContentManagerView.tsx | Content management |
| LiveView.tsx | Live recording |
| EditorView.tsx | Video editor |
| SettingsView.tsx | App settings |
| ShortsFactoryView.tsx | Shorts production |

### Stores
- `shortsFactoryStore.ts` — Shorts Factory state
- `shortsStore.ts` — Shorts management
- Likely others in `/stores` directory

### UI Components
- OBS Browser Overlay (`overlay-browser/`)
- ShortsPanel.tsx

---

## 14. Backend Services

### Server (core/server/)
| Component | Purpose |
|-----------|---------|
| http.py | FastAPI server, serves overlay, health/metrics endpoints |
| websocket.py | Real-time WebSocket for live chat |

**API Endpoints:**
- `GET /health` — Health check
- `GET /metrics` — Server metrics
- `GET /overlay` — Serve OBS overlay HTML
- WebSocket for live chat streaming

### Notifications (core/notifications/)
| Component | Purpose |
|-----------|---------|
| telegram_bot.py | Telegram notifications |
| alerts.py | Alert system |

### Chat (core/chat/)
- Real-time AI chat generation during recording
- Streaming responses to OBS overlay

---

## 15. Video Processing

### Longform Pipeline (core/video/)
| Component | Purpose |
|-----------|---------|
| editor_engine.py | Main editing engine |
| exporter.py | Video export with GPU support |
| loader.py | Video loading |
| runner.py | Processing runner |
| watcher.py | Folder watcher |

### Shorts Pipeline (core/video/)
| Component | Purpose |
|-----------|---------|
| shorts_engine.py | Shorts processing |
| shorts_exporter.py | 9:16 vertical export |
| shorts_scorer.py | Quality scoring |
| shorts_vision.py | Frame analysis |

### Audio (core/audio/)
- Audio capture from mic + desktop
- VAD (Voice Activity Detection)

### Vision (core/vision/)
- Frame extraction for classification

### Whisper (core/whisper/)
- faster-whisper transcription

---

## 16. Scheduler

### scheduler.py
- Rule-based scheduling (not LLM)
- Matches content topic to account topics
- Respects daily upload caps (longform + shorts separately)
- Uses preferred posting times per account
- Adds jitter to avoid bot-like patterns
- Minimum 15 min gap between uploads

### scheduled_jobs.py
- Cron-based job definitions
- Nightly research runs
- Analytics syncs

---

## 17. Upload System

### Upload Worker (core/uploader/worker.py)
- Sequential job processor using Playwright
- One job at a time
- Handles intervention states (login, CAPTCHA, 2FA)
- Telegram notifications on completion/failure

### Upload Adapter (core/uploader/adapters/youtube.py)
- 14-step upload flow:
  1. navigate
  2. check_login
  3. open_upload
  4. attach_file
  5. wait_processing
  6. fill_title
  7. fill_description
  8. set_thumbnail
  9. set_not_for_kids
  10. advance_to_visibility
  11. set_visibility
  12. submit
  13. confirm

- Resume capability from last successful step
- Persistent Playwright profiles per account

### Profiles (core/uploader/profiles.py)
- Manages persistent browser profiles
- Profile per YouTube account

---

## 18. Research Pipeline

### Components (core/content_manager/)
| Component | Purpose |
|-----------|---------|
| research_agent.py | Main research orchestrator |
| apify_adapter.py | Apify scraper integration |
| scraper_adapter.py | yt-dlp wrapper |
| strategist.py | Query generation |
| nightly_research.py | Nightly automation |
| vip_interceptor.py | VIP channel polling |
| classifier.py | Content classification |
| content_filter.py | Filtering logic |
| db.py | Database operations |
| youtube_api.py | YouTube Data API |

### Research Flow
1. **Phase 1:** Flat search via yt-dlp (500 results/query)
2. **Phase 2:** Deduplication + enrichment (YouTube Data API)
3. **Phase 3:** Outlier detection (3x channel avg views)
4. **Phase 4:** AI Vibe Check (Gemini, score 1-10)
5. **Phase 5:** Brief generation (target account persona)
6. **Phase 6:** Purge unchecked candidates
7. **Phase 7:** VIP channel polling

### Nightly Pipeline
- Strategist generates queries
- Runs research for all pillars
- Polls VIP channels
- Generates daily report

---

## 19. Workspace Structure

```
workspace/
├── content_manager/
│   └── uploaded/      # Uploaded content
├── logs/              # Application logs
├── longform/          # Longform recordings
│   └── research_inbox/
├── shorts_factory/    # Shorts Factory
│   └── research_inbox/
├── uploader/          # Upload artifacts
└── lre.db            # SQLite database
```

---

## 20. Configuration Files

### config.defaults.yaml
- Whisper settings (model, device, VAD)
- Audio capture (mic/desktop devices)
- Chat (interval, max messages)
- Zoom (thresholds, duration)
- Server (ports)
- AI models (primary + fallback)
- Research (daily targets, thresholds)
- Apify settings

### config/research_queries.yaml
- 8 content pillars
- 79 total queries
- Per-pillar max_age_hours

### plans/ Directory
| Plan | Status |
|------|--------|
| architecture-code-quality-review.md | Review |
| mac-migration-samantha.md | In progress |
| reactor-research-vip-channels.md | Done |
| research-feedback-loop.md | Done |
| research-refinement-plan.md | Done |
| shorts-crossposting-expansion.md | Done |
| system-audit-report.md | This file |

---

## 21. Known Issues (from audit)

### Data Quality
1. **35 candidates with NULL category** — pillar not being stored properly
2. **0 longform content in cm_content** — recordings not populating DB

### Scalability
1. **Only 2 accounts** — need 20 for full brand
2. **Only 2 source mappings** — need more for smart routing

### Pipeline Gaps
1. **No upload jobs in queue** — pipeline appears idle
2. **No research feedback entries** — not tracking performance
3. **5 shorts, 0 longform in DB** — content not flowing

---

## 24. Production Targets (Feb 16, 2026)

### Daily Targets
| Content | Target | Notes |
|---------|--------|-------|
| Longform | 10/day | 2 per pillar × 5 pillars |
| Shorts | 100+/day | Min 100, push for 500 |

### Pillars (5 Main)
1. **Drama** — Influencer drama, streamer controversy
2. **Finance** — Money, crypto, business news
3. **Gaming** — Twitch, esports, game drama
4. **Tech** — AI, silicon valley, startups
5. **Commentary** — Opinion, culture war, social issues

### Account Routing Strategy
- **Longform**: 2 per pillar → mapped to 5 pillar accounts
- **Shorts**: Round-robin across all 20 accounts (5 each)
- **Winners**: Double down on high-performing channels

### Pending Setup
- Create 5 pillar accounts for longform
- Create 15 more accounts for shorts distribution
- Map pillars to account IDs in cm_source_mappings
- Configure daily caps per account

---

## 22. Roadmap Status

From ROADMAP.md:

### What's Built (✅)
- Live AI Chat
- Auto Editor (Long-form)
- Shorts Factory
- Audio Capture + Whisper
- Research Agent (VIP + Deep)
- Content Manager DB
- Tauri v2 App
- YouTube Upload (Playwright)

### In Progress
- Phase 1: Hardening the Researcher
- Mac Migration

---

## 23. Files Summary

### Core Modules (core/)
| Module | Files |
|--------|-------|
| audio/ | 4 |
| chat/ | 3+ |
| content_manager/ | 27 |
| notifications/ | 3 |
| server/ | 3 |
| shorts_factory/ | 14 |
| uploader/ | 7+ |
| video/ | 15 |
| vision/ | 3+ |
| whisper/ | 3+ |

### Frontend (lre-app/)
- 6 main views
- Multiple stores
- Tauri v2 (Rust + React/TypeScript)

---

*End of Audit Report*
