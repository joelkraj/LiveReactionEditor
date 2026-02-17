# System Improvement Plan

**Last Updated:** February 17, 2026

---

## Overview

This plan covers all creative improvements to the LRE system for maximum automation and intelligence.

---

## Phase 1: Smart Automation

### 1.1 Auto-Approve

**What:** Automatically approve candidates with score ≥ 8

**Current:** 72 briefed, 0 approved (manual)

**Implementation:**
```python
# In research_agent.py vibe check
if final_score >= 8:
    status = "approved"  # Auto-approve
elif final_score >= 6:
    status = "briefed"  # Keep as briefed for review
else:
    status = "rejected"
```

**Impact:** Zero manual approval for high-confidence candidates

---

### 1.2 Smart Queue

**What:** Auto-fill upload queue based on pillar targets

**Target:**
- Drama: 2/day
- Finance: 2/day
- Gaming: 2/day
- Tech: 2/day
- Commentary: 2/day

**Implementation:**
- Monitor approved queue
- If pillar below target, prioritize that pillar
- Auto-schedule to balance load

---

### 1.3 Viral Prediction

**What:** ML model predicts which approved videos will blow up

**Features:**
- Train on historical performance data
- Score based on: topic, title patterns, timing, source channel
- Flag "high potential" videos for priority upload

**Implementation:**
- New table: `cm_viral_predictions`
- Model: Simple logistic regression or random forest
- Features: views, engagement rate, sentiment, trend score

---

### 1.4 Auto-Repurpose

**What:** Detect best moments → auto-create shorts

**Flow:**
1. Longform uploaded
2. AI finds best 30-60 second clips
3. Auto-generate 3-5 shorts
4. Queue for upload

**Features:**
- Highlight detection (loud moments, emotional peaks)
- Auto-caption
- Auto-thumbnail

---

## Phase 2: Upload & Cross-Platform

### 2.1 Thumbnail A/B Testing

**What:** Auto-publish 3 thumbnails, winner gets impressions

**Flow:**
1. Upload with 3 thumbnail variants
2. Track impressions over 24 hours
3. Keep winner, swap out losers

**Implementation:**
- Use YouTube's native thumbnail feature (if available)
- Or: Upload with thumb A, swap after 24h

---

### 2.2 Cross-Platform Posting

**What:** Auto-post to YouTube, TikTok, Instagram

**Method:** Playwright browser automation (no API approvals needed)

**Supported Platforms:**
- YouTube (Long + Shorts) — Already working
- TikTok — NEW
- Instagram (Reels) — NEW

**How Playwright Works:**
```python
# Same pattern for all platforms
async def upload_video(browser, platform, video_path, caption):
    page = await browser.new_page()
    
    if platform == "tiktok":
        await page.goto("https://www.tiktok.com/upload")
        # Upload, add caption, post
        
    elif platform == "instagram":
        await page.goto("https://www.instagram.com/")
        # Upload reel, add caption, post
        
    elif platform == "youtube":
        await page.goto("https://studio.youtube.com")
        # Upload, add title, thumbnail, post
```

**Pros:**
- No API approvals needed
- Works for all platforms
- Same code pattern

**Cons:**
- Slower than API
- Use stealth mode to avoid detection
- One upload at a time per browser

---

### 2.3 Platform Adapter Architecture

**New Files:**
```
uploader/
├── adapters/
│   ├── youtube.py    # Existing
│   ├── tiktok.py     # NEW
│   └── instagram.py  # NEW
└── worker.py         # Modified to route to adapters
```

**Each Adapter Has:**
- `login(page)` — Authenticate (cookies or session)
- `upload(page, video_path, metadata)` — Post video
- `get_stats(page, video_id)` — Pull analytics

---

### 2.4 TikTok Specifics

**Upload Flow:**
1. Open tiktok.com/upload
2. Select video file
3. Add caption (with hashtags)
4. Select sound (optional)
5. Set visibility (public/private)
6. Click "Post"

**Format Requirements:**
- Aspect: 9:16 (1080x1920)
- Duration: 15s - 10min
- File: MP4

**Stealth Measures:**
- Rotate User-Agent
- Add random delays
- Use existing logged-in session

---

### 2.5 Instagram Specifics

**Upload Flow:**
1. Open instagram.com
2. Click "+" to create
3. Select video
4. Add caption + hashtags
5. Share as Reel

**Format Requirements:**
- Aspect: 9:16 (1080x1920)
- Duration: 15s - 90s
- File: MP4

**Stealth Measures:**
- Same as TikTok
- Rotate accounts if detected

---

### 2.7 Human-in-the-Loop (HITL)

**What:** Pause automation when stuck, notify user, wait for help

**Triggers:**
- Captcha detected
- Login required
- Rate limit hit
- Unknown error
- Account locked

**Flow:**
```
Automation Runs
      ↓
Stuck? (Captcha, Login, Error)
      ↓
PAUSE automation
      ↓
Send Telegram alert to user
      ↓
Wait for user response
      ↓
Resume or Skip
```

**Telegram Alert:**
```
⚠️ Upload Paused

Platform: TikTok
Issue: Captcha detected
Video: crypto_drama_reaction.mp4

Options:
[1] Solve Captcha (opens browser)
[2] Skip this video
[3] Retry
[4] Cancel
```

**Implementation:**
```python
async def upload_with_hitl(platform, video_path, metadata):
    try:
        result = await upload_video(platform, video_path, metadata)
        return result
        
    except CaptchaException:
        # Pause and notify
        alert = await telegram.send_alert(
            title="Captcha Detected",
            platform=platform,
            video=video_path,
            options=["Solve", "Skip", "Retry"]
        )
        
        # Wait for user response
        response = await wait_for_user(alert.message_id, timeout=300)
        
        if response == "Solve":
            # Open browser for user to solve
            await browser.pause()
            await user_solve_captcha()
            return await retry()
            
        elif response == "Skip":
            return {"status": "skipped", "reason": "user_skip"}
            
    except RateLimitException:
        # Notify and wait
        await telegram.send_alert("Rate limited, waiting 1 hour...")
        await asyncio.sleep(3600)
        return await retry()
```

**Notification Types:**
| Type | Urgency | Example |
|------|---------|---------|
| INFO | Low | Upload started |
| WARNING | Medium | Slow upload |
| ERROR | High | Captcha, login needed |
| CRITICAL | High | Account locked |

**Timeout:**
- Default wait: 5 minutes
- Max wait: 30 minutes
- Auto-skip after timeout

**YouTube:**
- Titles: Longer, descriptive (60 chars)
- Thumbnails: High contrast, big text
- Tags: SEO optimization

**TikTok:**
- Captions: Short, trendy
- Hashtags: Trending tags
- Sounds: Use trending audio

**Instagram:**
- Captions: Story-style
- Hashtags: Discovery-focused (5-10)
- Format: Clean, minimal

---

### 2.3 Platform-Specific Optimization

**YouTube:**
- Titles: Longer, descriptive
- Tags: SEO optimization
- Thumbnails: High contrast

**TikTok:**
- Titles: Short, trendy
- Captions: Auto-generated
- Sounds: Trending audio

**Instagram:**
- Titles: Minimal
- Hashtags: Discovery-focused
- Captions: Story-style

---

### 2.4 Performance Alerts

**Triggers:**
- Video hits 1K views
- Video hits 10K views
- Video hits 100K views
- CTR above average
- Watch time above average

**Delivery:**
- Telegram bot notification
- Dashboard badge

---

## Phase 3: Intelligence

### 4.1 Competitor Mirror

**What:** Alert when top competitors post

**Monitored Channels:**
- NerdCity
- Danny Gonzalez
- Kurtis Conner
- etc.

**Alert:**
- Telegram: "[NerdCity] just posted about [topic]"
- Recommendation: "React within 24 hours"

---

### 4.2 Trend Push Notifications

**What:** Real-time alerts when trends detected

**Sources:**
- Web search API
- Social media monitoring
- VIP channel activity

**Alert:**
- "AI drama trending - confidence 85%"
- "Should we react?"

---

### 4.3 Content Gap Detection

**What:** Find underserved topics

**Analysis:**
- What pillars have low performance?
- What topics have high search volume but low competition?
- Alert: "Finance + Drama = underserved"

---

### 4.4 Smart Scheduling

**What:** AI recommends optimal post times

**Based on:**
- Historical performance by day/hour
- Competitor posting patterns
- Trend timing

---

## Phase 4: Analytics Enhancements

### 5.1 Auto-Analytics Sync

**What:** Pull analytics automatically after upload

**Data Pulled:**
- Views
- Watch time %
- CTR
- Likes/comments
- Sub gained

**Update:**
- Memory system
- Performance dashboards

---

### 5.2 Predictive Analytics

**What:** Forecast video performance

**Prediction:**
- Expected views at 24h, 7d, 30d
- Win probability
- Recommended actions

---

### 5.3 Competitor Benchmarking

**What:** Compare to competitors

**Metrics:**
- Views per video
- Upload frequency
- Engagement rate
- Topic overlap

---

## Implementation Priority

| Priority | Feature | Effort | Impact |
|----------|---------|--------|--------|
| 1 | Auto-Approve | Low | High |
| 2 | Performance Alerts | Medium | Medium |
| 3 | Smart Queue | Medium | High |
| 4 | Competitor Mirror | Medium | High |
| 5 | TikTok/Instagram Support | High | High |
| 6 | Viral Prediction | High | High |
| 7 | Trend Push | Medium | Medium |
| 8 | Thumbnail A/B | High | Medium |
| 9 | Auto-Repurpose | High | High |
| 10 | Smart Scheduling | Medium | Medium |

---

## Quick Wins (Implement First)

### 1. Auto-Approve
- 5 lines of code
- Immediate time savings

### 2. Performance Alerts  
- Webhook to Telegram
- 30 minutes to implement

### 3. Smart Queue
- Modify scheduler logic
- 1-2 hours

### 4. Competitor Mirror
- Use existing VIP channel monitoring
- 1 hour

---

## Files to Modify

- `research_agent.py` - Auto-approve logic
- `scheduler.py` - Smart queue
- `analytics.py` - Auto-sync, alerts
- `telegram_bot.py` - Notifications
- `shorts_factory/` - Auto-repurpose
- `uploader/` - Add TikTok/Instagram adapters
- `overlay/` - Live stats

---

## New Files

- `cm_viral_model.py` - Viral prediction
- `cm_competitor_monitor.py` - Competitor tracking
- `cm_trend_alerts.py` - Trend notifications
- `uploader/adapters/tiktok.py` - TikTok upload via Playwright
- `uploader/adapters/instagram.py` - Instagram upload via Playwright
- `uploader/hitl.py` - Human-in-the-loop handler

---

*Plan ready for discussion.*
