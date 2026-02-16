# LiveReactionEditor v3 — Product Roadmap

*Last updated: Feb 16, 2026*

---

## What This Is

A content factory for reaction commentary creators. Scale 2-3 hours of recording into 20+ longform videos + 100+ shorts across 20 YouTube channels.

---

## What's Built (Foundation)

These features are complete and working:

| Feature | Status | Location |
|---------|--------|----------|
| **Live AI Chat** | ✅ Done | `core/chat/`, `overlay-browser/`, `LiveView.tsx` |
| **Auto Editor (Long-form)** | ✅ Done | `core/video/`, `EditorView.tsx` |
| **Shorts Factory** | ✅ Done | `core/shorts_factory/`, `ShortsFactoryView.tsx` |
| **Audio Capture + Whisper** | ✅ Done | `core/audio/`, `core/whisper/` |
| **Transcript Sync** | ✅ Done | `core/context/transcript_sync.py` |
| **Checkpoints + Running Facts** | ✅ Done | `core/context/` |
| **YouTube Upload (Playwright)** | ✅ Done | `core/uploader/` |
| **Tauri v2 Desktop App** | ✅ Done | `lre-app/` |

---

## Current Focus: Content Pipeline

The new core workflow. This is what we're actively building.

### Pipeline Overview

```
┌─────────────────┐
│  RESEARCH AGENT │ ← Find viral candidates (VIP polling + deep search)
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ RECORDING SESSION│ ← You react for 2-3 hours with hotkey markers
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  WATCHED FOLDERS│ ← Files land, auto-split by markers
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  AUTO-EDITING   │ ← Silence cuts + zooms per segment
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ CONTENT MANAGER │ ← Schedule + queue for 20 channels
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ UPLOAD AUTOMATION│ ← Playwright uploads to YouTube Studio
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│   ANALYTICS     │ ← Scrape views, CTR, retention
└────────┬────────┘
         │
         ▼ (feedback loop)
┌─────────────────┐
│  RESEARCH AGENT │ ← Better picks based on performance
└─────────────────┘
```

### Status by Component

| Component | Status | Notes |
|-----------|--------|-------|
| **Research Agent** | 🟡 In Progress | VIP polling works, deep search just fixed |
| **VIP Channel List** | 🟡 In Progress | You're building this now |
| **Recording Sessions** | 🟡 Partial | Hotkey markers exist, auto-split pending |
| **Watched Folders** | 🔴 Not Started | Need file watcher + marker parsing |
| **Auto-Editing** | ✅ Done | Uses existing editor |
| **Content Manager DB** | ✅ Done | `cm_*` tables in lre.db |
| **Account Management** | ✅ Done | 20 channels supported |
| **Scheduling** | 🟡 Partial | Rules exist, auto-scheduling pending |
| **Upload Automation** | ✅ Done | Playwright-based |
| **Analytics Scraping** | 🔴 Not Started | Need YouTube Studio scraper |
| **Feedback Loop** | 🔴 Not Started | Research learns from performance |

---

## Phase 1: Research Pipeline (Current)

**Goal:** Reliably discover 50-200 qualified candidates per day

### 1.1 VIP Polling ✅
- Poll trusted channels for new uploads
- Auto-bank with metadata enrichment
- Strict duration filtering (3-45 min)
- Hit tracking for VIP reputation

### 1.2 Deep Search 🟡
- Keyword-based search across pillars (drama, tech, finance, absurdity)
- 3-stage funnel: Friction Math → Semantic Triggers → AI Vibe Check
- **Just fixed:** NoneType crashes, strict metadata rejection
- **Next:** Test with real queries, tune filters

### 1.3 Candidate Pipeline
- [ ] Briefs generation (Gemini summaries)
- [ ] Approval workflow
- [ ] Queue building for recording sessions

---

## Phase 2: Recording → Content

**Goal:** Turn 2-3 hours of recording into edit-ready segments

### 2.1 Hotkey Markers
- [ ] OBS integration (or global hotkeys)
- [ ] Marker types: START, END, SKIP, HIGHLIGHT
- [ ] Timestamped log file per session

### 2.2 Watched Folders
- [ ] Monitor for new video files
- [ ] Parse marker log
- [ ] Split video by START/END markers
- [ ] Queue segments for editing

### 2.3 Auto-Edit Pipeline
- [ ] Apply existing editor to each segment
- [ ] Generate thumbnail candidates
- [ ] Extract transcript for metadata

---

## Phase 3: Scheduling & Upload

**Goal:** Distribute content across 20 channels intelligently

### 3.1 Smart Scheduling
- [ ] Per-channel daily caps (2 longs, 6 shorts)
- [ ] Time slot preferences per channel
- [ ] Jitter to avoid pattern detection
- [ ] Topic/account matching

### 3.2 Metadata Generation
- [ ] Title from transcript + AI
- [ ] Description with chapter markers
- [ ] Tags from content classification
- [ ] Thumbnail selection (AI or manual)

### 3.3 Upload Queue
- [ ] Priority queue per account
- [ ] Retry on failure
- [ ] Rate limit handling
- [ ] Status tracking (queued → uploading → uploaded → error)

---

## Phase 4: Analytics Feedback Loop

**Goal:** Research learns from performance

### 4.1 Analytics Scraping
- [ ] Scheduled YouTube Studio scraping
- [ ] Views, CTR, retention, watch time
- [ ] Per-video + per-channel metrics
- [ ] Store in `cm_analytics` table

### 4.2 Performance Signals
- [ ] Track which candidates performed best
- [ ] Score VIP channels by hit rate
- [ ] Identify trending topics from top performers
- [ ] A/B test thumbnails

### 4.3 Research Adaptation
- [ ] Weight VIP channels by performance
- [ ] Adjust keyword queries based on winners
- [ ] Boost similar content to past hits
- [ ] Deprioritize flopped formats

---

## Phase 5: Telegram Bot (Remote Control)

**Goal:** Manage the factory from your phone

### 5.1 Commands
- [ ] `/status` — pipeline health, queue counts
- [ ] `/research` — trigger VIP poll or deep search
- [ ] `/queue` — view upload queue
- [ ] `/approve` — approve pending candidates
- [ ] `/pause` / `/resume` — stop/start uploads

### 5.2 Notifications
- [ ] Research complete with candidate summary
- [ ] Upload success/failure alerts
- [ ] Daily performance digest
- [ ] Anomaly alerts (viral video detected)

---

## Phase 6: Cross-Platform (Future)

**Goal:** Shorts go to TikTok + Instagram

- [ ] TikTok upload automation
- [ ] Instagram Reels upload automation
- [ ] Platform-specific formatting
- [ ] Unified scheduling across platforms

---

## Success Metrics

| Metric | Target |
|--------|--------|
| Candidates discovered/day | 50-200 |
| Manual review time | < 30 min/day |
| Recording → upload ready | < 4 hours |
| Uploads/day (all channels) | 20+ longs, 100+ shorts |
| Human intervention | Minimal (exception-based) |

---

## Architecture Decisions

| Decision | Choice | Why |
|----------|--------|-----|
| Database | SQLite (`lre.db`) | Simple, local, adequate for single-user |
| Desktop App | Tauri v2 (React/TS) | Native performance, web UI familiarity |
| Backend | Python (FastAPI-style) | Rich ecosystem for ML/automation |
| YouTube Upload | Playwright | No API quotas, mimics human behavior |
| Research Scraper | yt-dlp | Battle-tested, no API limits |
| AI | Gemini + OpenRouter fallback | Cheap, fast, good quality |

---

## File Structure

```
LiveReactionEditor-v3/
├── core/
│   ├── audio/           # Capture, RMS detection
│   ├── chat/            # Live AI chat generation
│   ├── content_manager/ # Research, DB, scheduling ← CURRENT FOCUS
│   ├── context/         # Transcript sync, checkpoints
│   ├── shorts_factory/  # Shorts generation
│   ├── uploader/        # Playwright YouTube automation
│   ├── video/           # Editing engine
│   └── whisper/         # Transcription
├── lre-app/             # Tauri v2 desktop app
│   └── src/
│       └── views/
│           ├── ContentManagerView.tsx ← CURRENT FOCUS
│           ├── DashboardView.tsx
│           ├── EditorView.tsx
│           ├── LiveView.tsx
│           └── ShortsFactoryView.tsx
├── overlay-browser/     # OBS browser source for chat
├── prompts/             # LLM prompt templates
└── workspace/           # User data (videos, sessions, DB)
```

---

## What's Not In Scope

These are explicitly out of scope for now:

- ❌ Multi-user / SaaS
- ❌ Mobile app
- ❌ Browser-based editor
- ❌ Real-time collaboration
- ❌ Community features
- ❌ Monetization beyond your own channels

---

*This is a living document. Update as priorities shift.*
