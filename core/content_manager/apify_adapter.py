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
# Actor IDs
# ---------------------------------------------------------------------------

# Optimized actors for cost/performance (apidojo)
YOUTUBE_ACTOR_ID = "apidojo/youtube-scraper" 
TIKTOK_ACTOR_ID = "apidojo/tiktok-scraper"

# Sorting keys (internal -> actor specific mapping handled in methods)
SORT_RELEVANCE = "relevance"
SORT_DATE = "upload_date"
SORT_VIEWS = "view_count"


class ApifyAdapter:
    """Async wrapper around the Apify Python client."""

    def __init__(
        self,
        api_token: Optional[str] = None,
        max_results: int = 200,
    ):
        self.api_token = api_token or os.getenv("APIFY_API_TOKEN", "")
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
    # YouTube (apidojo/youtube-scraper)
    # -------------------------------------------------------------------

    async def search_youtube(
        self,
        query: Any,  # String or list of queries
        max_results: Optional[int] = None,
        sort_by: str = SORT_RELEVANCE,
        is_shorts: bool = False,
    ) -> List[Dict[str, Any]]:
        """
        Run YouTube scraper. Supports sorting by date/views.
        """
        limit = max_results or self.max_results
        client = self._get_client()

        # Handle list of queries by joining them
        search_keywords = query
        if isinstance(query, list):
            search_keywords = ", ".join(query)

        # Input format for apidojo/youtube-scraper
        run_input = {
            "keywords": search_keywords,
            "maxItems": limit,
            "sort": sort_by,
        }
        
        # If searching for shorts, we often need to refine the query or use actor filters
        # For now, appending 'shorts' to keyword is the most reliable way across actors
        if is_shorts:
            run_input["keywords"] = f"{query} shorts"

        log.info("Starting YouTube %sscrape for '%s' (sort=%s, max=%d)", 
                 "shorts " if is_shorts else "", query, sort_by, limit)

        try:
            # Shift blocking call to thread
            run = await asyncio.to_thread(client.actor(YOUTUBE_ACTOR_ID).call, run_input=run_input)
            if not run:
                return []
            
            dataset_id = run.get("defaultDatasetId")
            if not dataset_id:
                return []

            items = list(client.dataset(dataset_id).list_items().items)
            log.info("Appify returned %d items", len(items))
            return [self._normalize_youtube(i) for i in items]
            
        except Exception as e:
            log.error("Apify YouTube error: %s", e)
            return []

    async def search_youtube_shorts(
        self,
        queries: List[str],
        max_results: Optional[int] = None,
        sort_by: str = SORT_RELEVANCE,
    ) -> List[Dict[str, Any]]:
        """
        Batch search for shorts across multiple queries.
        """
        all_results = []
        for q in queries:
            all_results.extend(await self.search_youtube(q, max_results=max_results, sort_by=sort_by, is_shorts=True))
        return self._dedupe_results(all_results)
        
    def _dedupe_results(self, results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        seen = set()
        unique = []
        for r in results:
            url = r.get("source_url")
            if url and url not in seen:
                seen.add(url)
                unique.append(r)
        return unique

    # -------------------------------------------------------------------
    # TikTok (apidojo/tiktok-scraper)
    # -------------------------------------------------------------------

    async def search_tiktok(
        self,
        query: str,
        max_results: Optional[int] = None,
        sort_by: str = SORT_RELEVANCE,
    ) -> List[Dict[str, Any]]:
        """
        Run TikTok scraper.
        sort_by: 'relevance' (0) or 'date' (1)
        """
        limit = max_results or self.max_results
        client = self._get_client()

        # Map to valid apidojo sorts
        # 0=Relevance, 1=Time, 2=Common? (Check docs, usually 0 or 1)
        sort_code = 1 if sort_by == SORT_DATE else 0

        run_input = {
            "keywords": [query],
            "maxItems": limit,
            "sortType": sort_code, 
        }

        log.info("Starting TikTok scrape for '%s' (sort=%s)", query, sort_by)

        try:
            run = await asyncio.to_thread(client.actor(TIKTOK_ACTOR_ID).call, run_input=run_input)
            if not run:
                return []

            dataset_id = run.get("defaultDatasetId")
            items = list(client.dataset(dataset_id).list_items().items)
            return [self._normalize_tiktok(i) for i in items]

        except Exception as e:
            log.error("Apify TikTok error: %s", e)
            return []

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

    def _normalize_youtube(self, item: Dict[str, Any]) -> Dict[str, Any]:
        """Convert apidojo raw item to internal format."""
        
        # Apify apidojo item usually has 'id' or 'video_id'
        video_id = item.get("id") or item.get("videoId")
        if not video_id:
            return {}

        return {
            "source_url": f"https://www.youtube.com/watch?v={video_id}",
            "source_platform": "youtube",
            "source_title": item.get("title", ""),
            "source_channel": item.get("channel", {}).get("name") or item.get("author", {}).get("name") or "",
            "source_channel_url": item.get("channel", {}).get("url") or item.get("author", {}).get("url") or "",
            "source_views": self._parse_int(item.get("viewCount") or item.get("views")),
            "source_duration_seconds": self._parse_duration(item.get("duration")),
            "source_published_at": item.get("uploadDate") or item.get("publishedTime") or "",
            "channel_avg_views": 0,  
        }

    def _normalize_tiktok(self, item: Dict[str, Any]) -> Dict[str, Any]:
        """Convert apidojo raw item to internal format."""
        web_url = item.get("webVideoUrl") or item.get("videoUrl")
        if not web_url:
            return {}
        
        # apidojo/tiktok-scraper stricture varies, usually:
        author = item.get("authorMeta", {}) or item.get("author", {})
        stats = item.get("stats", {}) or item.get("statistics", {})

        return {
            "source_url": web_url,
            "source_platform": "tiktok",
            "source_title": item.get("text") or item.get("desc") or "",
            "source_channel": author.get("name") or author.get("nickName") or "",
            "source_channel_url": f"https://www.tiktok.com/@{author.get('name', '')}",
            "source_views": self._parse_int(stats.get("playCount") or stats.get("plays")),
            "source_duration_seconds": float(item.get("videoMeta", {}).get("duration", 0) or 0),
            "source_published_at": str(item.get("createTimeISO") or item.get("createTime") or ""),
            "likes": self._parse_int(stats.get("diggCount") or stats.get("likes")),
            "comments": self._parse_int(stats.get("commentCount") or stats.get("comments")),
        }
    
    @staticmethod
    def _parse_int(val: Any) -> int:
        try:
            return int(val)
        except:
            return 0
            
    @staticmethod
    def _parse_duration(val: Any) -> float:
        if isinstance(val, (int, float)):
             return float(val)
        if isinstance(val, str):
             return _parse_iso_duration(val)
        return 0.0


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
