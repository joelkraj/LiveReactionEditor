"""YouTube Data API v3 client for fast batch metadata enrichment."""
import os
import logging
import aiohttp
from typing import Dict, List, Optional, Any

log = logging.getLogger(__name__)

# YouTube API endpoints
VIDEOS_URL = "https://www.googleapis.com/youtube/v3/videos"


class YouTubeAPIClient:
    """Batch-fetch video metadata via YouTube Data API v3."""
    
    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.environ.get("YOUTUBE_API_KEY")
        if not self.api_key:
            raise ValueError("YOUTUBE_API_KEY not set")
        
        self.session: Optional[aiohttp.ClientSession] = None
    
    async def _get_session(self) -> aiohttp.ClientSession:
        if self.session is None or self.session.closed:
            self.session = aiohttp.ClientSession()
        return self.session
    
    async def close(self):
        if self.session and not self.session.closed:
            await self.session.close()
    
    async def get_video_metadata(self, video_ids: List[str]) -> Dict[str, Dict[str, Any]]:
        """
        Fetch metadata for up to 50 videos in a single API call.
        
        Returns dict mapping video_id -> {
            "views": int,
            "likes": int,
            "comments": int,
            "duration_seconds": int,
            "published_at": str,
            "title": str,
            "channel_id": str,
            "channel_title": str,
        }
        """
        if not video_ids:
            return {}
        
        # YouTube API accepts max 50 IDs per call
        results = {}
        
        for i in range(0, len(video_ids), 50):
            batch = video_ids[i:i+50]
            batch_results = await self._fetch_batch(batch)
            results.update(batch_results)
        
        return results
    
    async def _fetch_batch(self, video_ids: List[str]) -> Dict[str, Dict[str, Any]]:
        """Fetch a single batch of up to 50 videos."""
        session = await self._get_session()
        
        params = {
            "id": ",".join(video_ids),
            "key": self.api_key,
            "part": "statistics,contentDetails,snippet",
            "maxResults": 50,
        }
        
        try:
            async with session.get(VIDEOS_URL, params=params) as resp:
                if resp.status == 403:
                    # Quota exceeded or key invalid
                    error = await resp.text()
                    log.error("YouTube API 403: %s", error[:200])
                    return {}
                
                if resp.status != 200:
                    error = await resp.text()
                    log.warning("YouTube API error %d: %s", resp.status, error[:200])
                    return {}
                
                data = await resp.json()
        except Exception as e:
            log.warning("YouTube API request failed: %s", e)
            return {}
        
        results = {}
        items = data.get("items", [])
        
        for item in items:
            vid = item.get("id", "")
            if not vid:
                continue
            
            snippet = item.get("snippet", {})
            stats = item.get("statistics", {})
            content = item.get("contentDetails", {})
            
            # Parse duration (PT1H2M3S format)
            duration_str = content.get("duration", "PT0S")
            duration_seconds = self._parse_duration(duration_str)
            
            results[vid] = {
                "views": self._safe_int(stats.get("viewCount")),
                "likes": self._safe_int(stats.get("likeCount")),
                "comments": self._safe_int(stats.get("commentCount")),
                "duration_seconds": duration_seconds,
                "published_at": snippet.get("publishedAt", ""),
                "title": snippet.get("title", ""),
                "channel_id": snippet.get("channelId", ""),
                "channel_title": snippet.get("channelTitle", ""),
            }
        
        return results
    
    @staticmethod
    def _safe_int(val: Optional[str]) -> int:
        """Safely convert string to int."""
        if val is None:
            return 0
        try:
            return int(val)
        except (ValueError, TypeError):
            return 0
    
    @staticmethod
    def _parse_duration(duration: str) -> int:
        """Parse ISO 8601 duration (PT1H2M3S) to seconds."""
        import re
        
        if not duration or not duration.startswith("PT"):
            return 0
        
        # Remove PT prefix
        duration = duration[2:]
        
        hours = 0
        minutes = 0
        seconds = 0
        
        # Match hours
        h_match = re.search(r"(\d+)H", duration)
        if h_match:
            hours = int(h_match.group(1))
        
        # Match minutes
        m_match = re.search(r"(\d+)M", duration)
        if m_match:
            minutes = int(m_match.group(1))
        
        # Match seconds
        s_match = re.search(r"(\d+)S", duration)
        if s_match:
            seconds = int(s_match.group(1))
        
        return hours * 3600 + minutes * 60 + seconds


# Singleton for convenience
_client: Optional[YouTubeAPIClient] = None


def get_youtube_client() -> YouTubeAPIClient:
    """Get or create the YouTube API client singleton."""
    global _client
    if _client is None:
        _client = YouTubeAPIClient()
    return _client
