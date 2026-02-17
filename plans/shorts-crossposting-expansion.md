# Shorts & Cross-Posting Expansion Plan

**Goal:** Scale from longform-only to shorts + cross-platform posting (TikTok, Instagram) to maximize reach and grow a top reaction brand.

---

## Phase 1: Shorts Production Pipeline

### Current State
- Longform pipeline: Research → Brief → Record → Split → Upload
- Shorts not yet integrated into automated pipeline

### Target Setup
- Daily target: 100 shorts (per roadmap)
- Source: Same research candidates, but sliced differently
- Workflow: Longform recording → auto-generate shorts from best moments

### Implementation

#### 1.1 Shorts Slice Detection
Add AI-driven moment detection to identify "shorts-worthy" clips from longform recordings:
- **Hook detection:** First 10 seconds with high engagement potential
- **Peak moments:** Funny/reaction spikes in the audio
- ** cliffhangers:** End on a question or teaser

```python
# In split_engine.py - new detect_shorts_moments()
def detect_shorts_moments(video_path, min_duration=15, max_duration=60):
    """Use audio analysis to find shorts-worthy moments."""
    # 1. Load audio with faster-whisper
    # 2. Detect laughter/excitement spikes
    # 3. Find 15-60s segments around peaks
    # 4. Return list of (start, end, reason) tuples
```

#### 1.2 Auto-Generate Shorts Metadata
For each detected moment:
- Generate title (hook-based)
- Generate description (context from brief)
- Select thumbnail frame
- Add hashtags

#### 1.3 Queue Shorts for Upload
- Add to `cm_content` with `content_type = 'short'`
- Separate queue from longform
- Respect shorts upload limits per account

#### 1.4 Upload Priority
- Shorts upload first (algorithm favors fresh content)
- Batch upload at optimal times (morning + evening)

---

## Phase 2: TikTok Cross-Posting

### Current State
- Only YouTube accounts configured
- No TikTok/IG integration

### Target Setup
- Post to TikTok and Instagram Reels in addition to YouTube
- Same content, platform-optimized versions

### Implementation

#### 2.1 TikTok API Setup
```python
# core/uploader/adapters/tiktok.py (new file)
from TikTokApi import TikTokApi

class TikTokUploader:
    def __init__(self, credentials_path: str):
        self.credentials = json.load(open(credentials_path))
        self.api = TikTokApi()
        
    def upload_video(self, video_path: str, title: str, tags: list):
        # 1. Trim to TikTok format (max 10 min, prefer 30-60s)
        # 2. Add TikTok-safe description
        # 3. Upload via TikTok API
        # 4. Return TikTok URL
```

**API Access:**
- TikTok API: https://developers.tiktok.com/
- Need: TikTok Developer Account → Create App → Get Client Key/Secret

#### 2.2 Instagram Reels API
```python
# core/uploader/adapters/instagram.py (new file)
from instagrapi import Client

class InstagramUploader:
    def __init__(self, credentials_path: str):
        self.credentials = json.load(open(credentials_path))
        self.client = Client()
        self.client.login(username, password)
        
    def upload_reel(self, video_path: str, caption: str, tags: list):
        # 1. Trim to Reels format
        # 2. Upload as Reel (not feed post)
        # 3. Return Instagram URL
```

**API Access:**
- Instagram Basic Display API: https://developers.facebook.com/
- Need: Facebook Developer Account → Create App → Instagram Basic Display

#### 2.3 Multi-Platform Upload Flow
```python
# core/uploader/multi_platform.py
def upload_to_all_platforms(content_id: str, platforms: list):
    """Upload content to YouTube + TikTok + Instagram."""
    
    # 1. Get content + metadata from DB
    content = db.get_content(content_id)
    
    # 2. For each platform, trim appropriately
    for platform in platforms:
        if platform == 'youtube':
            upload_youtube(content)
        elif platform == 'tiktok':
            trim_for_tiktok(content)  # 30-60s, vertical
            upload_tiktok(content)
        elif platform == 'instagram':
            trim_for_reels(content)  # 30-90s, vertical
            upload_instagram(content)
    
    # 3. Update DB with all platform URLs
    db.update_platform_urls(content_id, youtube_url, tiktok_url, ig_url)
```

---

## Phase 3: Platform-Specific Optimization

### 3.1 TikTok Optimization
- **Aspect ratio:** 9:16 (1080x1920)
- **Duration:** 15-60s optimal, up to 10 min
- **Hook:** First 1-3 seconds critical
- **Sound:** Use trending sounds when possible
- **Hashtags:** #fyp #foryou #reaction #drama

### 3.2 Instagram Reels Optimization
- **Aspect ratio:** 9:16 (1080x1920)
- **Duration:** 15-90s
- **Hook:** First 1-3 seconds
- **Cover:** Auto-generate from video frame
- **Hashtags:** #reels #fyp #trending #reaction

### 3.3 YouTube Shorts (Already Supported)
- **Aspect ratio:** 9:16
- **Duration:** 15-60s
- **Title:** Hook + keywords
- **Hashtags:** #Shorts #Reaction #Drama

---

## Phase 4: Scheduling Strategy

### Optimal Upload Times
| Platform | Morning | Evening | Weekend |
|---------|---------|---------|---------|
| YouTube Shorts | 9-11 AM | 6-8 PM | 10 AM - 2 PM |
| TikTok | 7-9 AM | 7-9 PM | All Day |
| Instagram | 8-10 AM | 6-8 PM | 12-4 PM |

### Upload Order
1. **TikTok** — Post first, fastest algorithm
2. **Instagram** — Cross-post from TikTok
3. **YouTube Shorts** — Last, let others drive initial views

---

## Phase 5: Analytics Sync

### 5.1 Track Performance Across Platforms
```python
# core/content_manager/platform_analytics.py
def sync_platform_analytics(content_id: str):
    """Fetch analytics from all platforms."""
    youtube_analytics = youtube_api.get_stats(video_id)
    tiktok_analytics = tiktok_api.get_stats(video_id)
    ig_analytics = instagram_api.get_stats(shortcode)
    
    # Store in DB
    db.update_analytics(content_id, {
        'youtube_views': youtube_analytics['views'],
        'tiktok_views': tiktok_analytics['views'],
        'ig_views': ig_analytics['views'],
        'total_reach': sum(all_platforms)
    })
```

### 5.2 Cross-Platform Feedback Loop
- If TikTok blows up → prioritize similar content for longform
- If YouTube Shorts underperform → adjust hooks
- Feed performance data back to research agent

---

## Implementation Order

### Week 1-2: Shorts Detection
- [ ] Add moment detection to split engine
- [ ] Auto-generate shorts metadata
- [ ] Add shorts to upload queue

### Week 3-4: TikTok Integration
- [ ] Create TikTok developer app
- [ ] Build TikTokUploader class
- [ ] Test upload flow

### Week 5-6: Instagram Integration
- [ ] Create Instagram developer app  
- [ ] Build InstagramUploader class
- [ ] Test upload flow

### Week 7-8: Multi-Platform Workflow
- [ ] Implement multi_platform upload
- [ ] Add platform-specific trimming
- [ ] Set up scheduling

### Week 9-10: Analytics & Optimization
- [ ] Build analytics sync
- [ ] Create cross-platform dashboard
- [ ] Tune based on performance data

---

## API Keys Needed

| Platform | Key | Where |
|----------|-----|-------|
| TikTok | Client Key/Secret | developers.tiktok.com |
| Instagram | Access Token | developers.facebook.com |
| (YouTube | Already configured) | |

---

## Notes

- **Vertical video is key** — record in 9:16 or auto-crop
- **TikTok algorithm rewards consistency** — post daily
- **Repurpose, don't just cross-post** — trim/edit for each platform
- **Sound matters on TikTok** — trending audio = reach

---

**Owner:** Joel
**Status:** Planning
**Priority:** High — scaling to 20+ channels requires shorts + cross-platform
