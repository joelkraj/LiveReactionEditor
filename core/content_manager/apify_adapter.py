"""
Apify SDK wrapper for content research.

Triggers YouTube and TikTok scraper actors, parses results into
a normalized format for the research pipeline.

Requires APIFY_API_TOKEN in environment.
"""

import asyncio
import logging
import os
from typing import Any, Dict, List, Optional

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Actor IDs (configurable via config.defaults.yaml)
# ---------------------------------------------------------------------------

DEFAULT_YOUTUBE_ACTOR = "streamers/youtube-scraper"
DEFAULT_TIKTOK_ACTOR = "clockworks/tiktok-video-scraper"


class ApifyAdapter:
    """Async wrapper around the Apify Python client."""

    def __init__(
        self,
        api_token: Optional[str] = None,
        youtube_actor: str = DEFAULT_YOUTUBE_ACTOR,
        tiktok_actor: str = DEFAULT_TIKTOK_ACTOR,
        max_results: int = 200,
    ):
        self.api_token = api_token or os.getenv("APIFY_API_TOKEN", "")
        self.youtube_actor = youtube_actor
        self.tiktok_actor = tiktok_actor
        self.max_results = max_results
        self._client = None

    def _get_client(self):
        """Lazy-init Apify client."""
        if self._client is None:
            try:
                from apify_client import ApifyClient
            except ImportError:
                raise ImportError(
                    "apify-client package not installed. Run: pip install apify-client"
                )
            if not self.api_token:
                raise ValueError(
                    "APIFY_API_TOKEN not set. Add it to your .env file."
                )
            self._client = ApifyClient(self.api_token)
        return self._client

    # -------------------------------------------------------------------
    # YouTube
    # -------------------------------------------------------------------

    async def search_youtube(
        self,
        queries: List[str],
        max_results: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """
        Run YouTube scraper for multiple search queries.

        Returns normalized list of video dicts:
        {source_url, source_platform, source_title, source_channel,
         source_views, source_duration_seconds, source_published_at,
         channel_avg_views}
        """
        limit = max_results or self.max_results
        client = self._get_client()

        run_input = {
            "searchQueries": queries,
            "maxResults": limit,
            "maxResultsShorts": 0,
        }

        log.info(
            "Starting YouTube scrape: %d queries, max %d results",
            len(queries), limit,
        )

        result = await asyncio.to_thread(
            self._run_actor, client, self.youtube_actor, run_input
        )

        videos = self._parse_youtube_results(result)
        log.info("YouTube scrape returned %d videos", len(videos))
        return videos

    async def search_youtube_shorts(
        self,
        queries: List[str],
        max_results: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """Run YouTube scraper focused on Shorts."""
        limit = max_results or self.max_results
        client = self._get_client()

        run_input = {
            "searchQueries": queries,
            "maxResults": 0,
            "maxResultsShorts": limit,
        }

        log.info(
            "Starting YouTube Shorts scrape: %d queries, max %d results",
            len(queries), limit,
        )

        result = await asyncio.to_thread(
            self._run_actor, client, self.youtube_actor, run_input
        )

        videos = self._parse_youtube_results(result)
        log.info("YouTube Shorts scrape returned %d videos", len(videos))
        return videos

    # -------------------------------------------------------------------
    # TikTok
    # -------------------------------------------------------------------

    async def search_tiktok(
        self,
        queries: List[str],
        max_results: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """
        Run TikTok scraper for multiple search queries.

        Returns normalized list of video dicts.
        """
        limit = max_results or self.max_results
        client = self._get_client()

        run_input = {
            "searchQueries": queries,
            "resultsPerPage": min(limit, 100),
            "maxRequestsPerCrawl": limit,
        }

        log.info(
            "Starting TikTok scrape: %d queries, max %d results",
            len(queries), limit,
        )

        result = await asyncio.to_thread(
            self._run_actor, client, self.tiktok_actor, run_input
        )

        videos = self._parse_tiktok_results(result)
        log.info("TikTok scrape returned %d videos", len(videos))
        return videos

    # -------------------------------------------------------------------
    # Actor runner
    # -------------------------------------------------------------------

    def _run_actor(
        self, client, actor_id: str, run_input: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Synchronously run an Apify actor and return dataset items."""
        try:
            run = client.actor(actor_id).call(run_input=run_input)
            dataset_id = run.get("defaultDatasetId")
            if not dataset_id:
                log.warning("No dataset returned from actor %s", actor_id)
                return []
            items = list(
                client.dataset(dataset_id).iterate_items()
            )
            return items
        except Exception as e:
            log.error("Apify actor %s failed: %s", actor_id, e)
            return []

    # -------------------------------------------------------------------
    # Result parsers
    # -------------------------------------------------------------------

    @staticmethod
    def _parse_youtube_results(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Normalize YouTube scraper output to standard candidate format."""
        videos = []
        for item in items:
            video_id = item.get("id", "")
            if not video_id:
                continue

            url = f"https://www.youtube.com/watch?v={video_id}"

            # Parse duration string "PT5M30S" or seconds
            duration = item.get("duration", 0)
            if isinstance(duration, str):
                duration = _parse_iso_duration(duration)

            videos.append({
                "source_url": url,
                "source_platform": "youtube",
                "source_title": item.get("title", ""),
                "source_channel": item.get("channelName", ""),
                "source_views": item.get("viewCount", 0) or 0,
                "source_duration_seconds": float(duration),
                "source_published_at": item.get("date", ""),
                "channel_avg_views": item.get("channelAvgViews", 0) or 0,
            })
        return videos

    @staticmethod
    def _parse_tiktok_results(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Normalize TikTok scraper output to standard candidate format."""
        videos = []
        for item in items:
            url = item.get("webVideoUrl", "") or item.get("url", "")
            if not url:
                continue

            videos.append({
                "source_url": url,
                "source_platform": "tiktok",
                "source_title": item.get("text", "") or item.get("desc", ""),
                "source_channel": item.get("authorMeta", {}).get("name", ""),
                "source_views": item.get("playCount", 0) or item.get("views", 0) or 0,
                "source_duration_seconds": float(
                    item.get("videoMeta", {}).get("duration", 0)
                    or item.get("duration", 0)
                ),
                "source_published_at": item.get("createTimeISO", ""),
                "channel_avg_views": 0,  # TikTok doesn't provide this directly
            })
        return videos


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _parse_iso_duration(iso: str) -> float:
    """Parse ISO 8601 duration (PT5M30S) to seconds."""
    if not iso or not iso.startswith("PT"):
        return 0.0
    iso = iso[2:]  # strip "PT"
    total = 0.0
    num = ""
    for ch in iso:
        if ch.isdigit() or ch == ".":
            num += ch
        elif ch == "H" and num:
            total += float(num) * 3600
            num = ""
        elif ch == "M" and num:
            total += float(num) * 60
            num = ""
        elif ch == "S" and num:
            total += float(num)
            num = ""
    return total
