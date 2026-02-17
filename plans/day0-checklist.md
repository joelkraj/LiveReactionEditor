# Day 0 Pre-Flight Checklist

**Date:** February 17, 2026 (Day 0)

---

## Pre-Flight Status

### 1. Research Pipeline

| Task | Status | Notes |
|------|--------|-------|
| Run research for all pillars | ⏳ | Generate 10+ candidates |
| Verify briefed candidates in DB | ✅ | 72 briefed, 4 approved |
| Test VIP channel polling | ⏳ | Should find sources |
| Check vibe check is working | ✅ | Threshold lowered to 6 |

### 2. Accounts

| Task | Status | Notes |
|------|--------|-------|
| Verify 2 connected accounts | ✅ | bodaActual, bodaActually |
| Test YouTube login profiles | ⏳ | Playwright profiles work |
| Configure daily upload caps | ✅ | Set to 4 per account |
| Verify channel URLs in DB | ⏳ | Match actual channels |

### 3. Shorts Factory

| Task | Status | Notes |
|------|--------|-------|
| Test hotkey logger | ⏳ | Keys 1/2/3 work |
| Test folder watcher | ⏳ | Detects new files |
| Test clip detector | ⏳ | Finds marked segments |
| Test export (1080x1920) | ⏳ | Renders correctly |
| Test webcam overlay | ⏳ | Positioned correctly |

### 4. Upload Pipeline

| Task | Status | Notes |
|------|--------|-------|
| Test upload to test video | ⏳ | Verify works |
| Test title/description fill | ⏳ | Metadata applies |
| Test thumbnail upload | ⏳ | Custom thumb works |
| Verify upload caps enforced | ⏳ | Don't exceed 4/day |

### 5. Database

| Task | Status | Notes |
|------|--------|-------|
| Verify candidates in DB | ⏳ | 10+ briefed |
| Verify accounts in DB | ⏳ | 2 connected |
| Verify VIPs populated | ⏳ | 43 channels |
| Verify blacklist working | ⏳ | Filters reactors |
| Check NULL category issue | ⏳ | Candidates have pillar |

### 6. Recording Setup

| Task | Status | Notes |
|------|--------|-------|
| Test OBS recording | ⏳ | Video + audio capture |
| Test hotkey listener | ⏳ | Global keypress works |
| Test Wave Link audio | ⏳ | Mic + desktop separate |
| Test overlay browser | ⏳ | Chat overlay shows |

### 7. Scheduler

| Task | Status | Notes |
|------|--------|-------|
| Verify nightly research cron | ⏳ | Runs at 2AM |
| Check scheduling logic | ⏳ | Times distributed |
| Verify account capacity | ⏳ | Respects caps |

### 8. Cross-Post Prep (Not Required Day 0)

| Task | Status | Notes |
|------|--------|-------|
| TikTok API setup | 🔲 | Future |
| Instagram API setup | 🔲 | Future |

---

## Day 0 Goals

### Must Have
- [ ] 10+ briefed candidates ready to record
- [ ] Recording workflow tested (OBS + hotkeys)
- [ ] Shorts factory tested (export a test short)
- [ ] Upload tested (1 test video)

### Should Have
- [ ] All 8 pillars generating candidates
- [ ] VIP polling returning sources
- [ ] Scheduler distributing uploads

### Nice to Have
- [ ] Multiple accounts configured
- [ ] Source mappings for pillars
- [ ] Cross-posting set up

---

## Test Sessions to Run

### 1. Research Test
```bash
python -m core.content_manager.research_agent --run
```
Verify: Candidates appear in DB

### 2. Recording Test
1. Open OBS
2. Start recording
3. Press hotkey 1 (start reaction)
4. Play a video
5. Press hotkey 2 (end reaction)
6. Stop recording
7. Drop file in shorts_factory/inbox
8. Verify watcher detects it

### 3. Upload Test
```bash
python test_upload_dry.py
```
Or: Upload 1 real video to test channel

### 4. Shorts Export Test
1. Create test short in editor
2. Export as 1080x1920
3. Verify output file

---

## Quick Commands

### Check Candidates
```python
python -c "import sqlite3; conn = sqlite3.connect('lre.db'); print(f'Briefed: {conn.execute(\"SELECT COUNT(*) FROM cm_research_candidates WHERE status=?\", (\"briefed\",)).fetchone()[0]}')"
```

### Check Accounts
```python
python -c "import sqlite3; conn = sqlite3.connect('lre.db'); [print(a) for a in conn.execute('SELECT name, status FROM cm_accounts').fetchall()]"
```

### Run Research
```bash
python -m core.content_manager.run_cycle
```

### Start Shorts Factory
```bash
python -m core.shorts_factory.runner
```

---

## Notes

- Day 0 = February 17, 2026
- Joel's first full workflow day
- Target: 10 longform + 100 shorts
- 8 hours of recording

---

*Run through this checklist before recording starts.*
