# Creator Dashboard & Shorts Factory Plan

---

## 1. Creator Dashboard (White-Label Frontend)

### Purpose
Give creators a simple interface to:
- See assigned content to react to
- Upload their reactions
- Track their performance
- See earnings

### What Creators See

```
┌─────────────────────────────────────────┐
│  🎬 BODA CREATOR DASHBOARD             │
│                                         │
│  Welcome, [Creator Name]!               │
│                                         │
│  📹 TODAY'S ASSIGNMENTS                │
│  ┌─────────────────────────────────┐   │
│  │ Video 1: "Crazy Crypto Drama"   │   │
│  │ [React Now] [Skip]              │   │
│  └─────────────────────────────────┘   │
│  ┌─────────────────────────────────┐   │
│  │ Video 2: "Tech CEO Fails"       │   │
│  │ [React Now] [Skip]              │   │
│  └─────────────────────────────────┘   │
│                                         │
│  📊 YOUR STATS                         │
│  Videos This Week: 5                   │
│  Total Views: 125,000                  │
│  Your Earnings: $312.50               │
│                                         │
│  📅 UPCOMING SCHEDULE                  │
│  - Mon: 2 videos                       │
│  - Tue: 3 videos                       │
└─────────────────────────────────────────┘
```

### What Creators DON'T See
- ❌ Research Agent
- ❌ Content Strategist
- ❌ Analytics Dashboard
- ❌ Upload Queue
- ❌ Other creators' data

### Technical Implementation

**Frontend:**
- Simple React app
- White-label (configurable name/logo)
- Mobile-responsive

**Backend:**
- New API endpoints for creator actions
- Limited data access (only their content)
- Authentication per creator

**Database:**
```sql
-- Creator accounts (limited access)
CREATE TABLE creator_accounts (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT UNIQUE,
    creator_type TEXT DEFAULT 'streamer',
    assigned_channels TEXT, -- JSON of YouTube channels
    earnings_share REAL DEFAULT 0.5,
    created_at TEXT
);

-- Creator content assignments
CREATE TABLE creator_assignments (
    id TEXT PRIMARY KEY,
    candidate_id TEXT,
    creator_id TEXT,
    status TEXT DEFAULT 'pending', -- pending, uploaded, rejected
    assigned_at TEXT,
    completed_at TEXT,
    video_url TEXT
);
```

---

## 2. Shorts Factory (Improvements)

### Current State
- Basic hotkey logger workflow
- Auto-export from longform (disabled for now)

### Improvements to Make

1. **Template System**
   - Pre-made Shorts templates
   - Intro/outro cards
   - Transition styles

2. **Auto-Chapter Detection**
   - Find best moments automatically
   - Highlight reels
   - Fail compilations

3. **Batch Processing**
   - Process multiple longforms at once
   - Queue system

4. **Cross-Posting**
   - Auto-post to TikTok, Reels, Shorts
   - Platform-specific formatting

### Not Yet (Per Joel's Request)
- ❌ Auto-generate shorts from longform
- Need to perfect the core process first

---

## Implementation Priority

| Priority | Feature | Effort | Impact |
|----------|---------|--------|--------|
| 1 | Creator Dashboard API | Medium | High |
| 2 | Creator Dashboard Frontend | High | High |
| 3 | Shorts Template System | Medium | Medium |
| 4 | Shorts Batch Processing | Medium | Medium |

---

## Files to Create/Modify

### New Files
- `core/content_manager/creator_api.py` - Creator endpoints
- `creator-dashboard/` - Frontend React app

### Modify
- `db.py` - Add creator tables
- `shorts_factory/` - Add templates

---

*Plan ready for execution.*
