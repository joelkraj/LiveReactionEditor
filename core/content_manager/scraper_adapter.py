"""
Scraper Adapter — yt-dlp-based content discovery engine.

Replaces the old ApifyAdapter with free, high-volume YouTube scraping.
Uses yt-dlp in metadata-only mode (no video downloads).

Phases:
  1. Bulk Flat Search: ytsearch500:query → 500 URLs per query, ~3-5s each
  2. Background Enrichment: Full metadata (view_count, upload_date) per video
  3. Re-scoring: ContentFilter re-evaluates bank as metrics update

Creator attribution is always preserved (uploader, uploader_url, channel_url).
"""

import asyncio
import logging
import os
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# yt-dlp sort mapping
# ---------------------------------------------------------------------------
# YouTube search supports these sort orders via yt-dlp's search URL params:
#   relevance  → default
#   upload_date → &sp=CAI%253D  (newest first)
#   view_count  → &sp=CAM%253D  (most viewed)
#   rating      → &sp=CAE%253D  (top rated)

SORT_RELEVANCE = "relevance"
SORT_DATE = "upload_date"
SORT_VIEWS = "view_count"


class ScraperAdapter:
    """High-volume YouTube scraper using yt-dlp metadata extraction.
    
    Drop-in replacement for ApifyAdapter — same method signatures,
    same output dict format.
    """

    def __init__(
        self,
        max_results_per_query: int = 500,
        enrich_workers: int = 8,
        enrich_delay: float = 0.5,
        cookies_from_browser: Optional[str] = None,
    ):
        self.max_results_per_query = max_results_per_query
        self.enrich_workers = enrich_workers
        self.enrich_delay = enrich_delay  # seconds between enrichment requests
        # Cookie support: "chrome", "firefox", "edge", etc.
        # Bypasses YouTube age-restriction + anti-bot checks
        self.cookies_from_browser = cookies_from_browser or os.environ.get("YT_COOKIES_BROWSER")
        if self.cookies_from_browser:
            log.info("yt-dlp cookie support enabled: browser=%s", self.cookies_from_browser)

    def _cookie_opts(self) -> dict:
        """Return yt-dlp cookie options if configured."""
        if self.cookies_from_browser:
            return {"cookiesfrombrowser": (self.cookies_from_browser,)}
        return {}

    # -------------------------------------------------------------------
    # Phase 1: Bulk Flat Search
    # -------------------------------------------------------------------

    async def search_youtube(
        self,
        query: Any,  # str or List[str]
        max_results: Optional[int] = None,
        sort_by: str = SORT_RELEVANCE,
        is_shorts: bool = False,
    ) -> List[Dict[str, Any]]:
        """
        Bulk flat YouTube search. Returns basic metadata instantly.
        
        For 500 results per query, this takes ~3-5 seconds.
        Returns: source_url, source_title, source_channel, source_duration_seconds
        Does NOT return view_count (use enrich_candidates() for that).
        """
        queries = query if isinstance(query, list) else [query]
        limit = max_results or self.max_results_per_query

        all_results = []
        for q in queries:
            search_query = q
            if is_shorts:
                search_query = f"{q} #shorts"

            results = await asyncio.to_thread(
                self._flat_search, search_query, limit, sort_by
            )
            all_results.extend(results)

        # Dedupe by URL
        all_results = self._dedupe_results(all_results)

        # For shorts, filter by duration
        if is_shorts:
            all_results = [
                v for v in all_results
                if 0 < v.get("source_duration_seconds", 0) <= 65
            ]

        log.info(
            "Flat search complete: %d unique %s for %d queries",
            len(all_results),
            "shorts" if is_shorts else "videos",
            len(queries),
        )
        return all_results

    async def search_youtube_shorts(
        self,
        queries: List[str],
        max_results: Optional[int] = None,
        sort_by: str = SORT_RELEVANCE,
    ) -> List[Dict[str, Any]]:
        """Batch search for YouTube Shorts across multiple queries."""
        return await self.search_youtube(
            queries, max_results=max_results, sort_by=sort_by, is_shorts=True
        )

    def fetch_channel_uploads(
        self, channel_id: str, max_results: int = 50
    ) -> List[Dict[str, Any]]:
        """
        Fetch the most recent videos from a channel's /videos tab.
        Uses yt-dlp in metadata-only mode.
        """
        import yt_dlp
        
        # PROVEN FIX: Use the 'Uploads' playlist (UU) instead of Channel URL
        # The 'UU' playlist is the system-generated chronological list of all videos
        # Channel ID format: UC<rest> -> Playlist ID: UU<rest>
        if channel_id.startswith("UC") and len(channel_id) > 2:
            uploads_playlist_id = "UU" + channel_id[2:]
            url = f"https://www.youtube.com/playlist?list={uploads_playlist_id}"
            log.info("Fetching uploads via UU playlist: %s (max=%d)", uploads_playlist_id, max_results)
        else:
            # Fallback for custom URLs or non-UC IDs
            url = f"https://www.youtube.com/channel/{channel_id}/videos?view=0&sort=dd"
            log.info("Fetching uploads from channel: %s (max=%d)", channel_id, max_results)
        
        ydl_opts = {
            "extract_flat": True,
            "quiet": True,
            "no_warnings": True,
            "ignoreerrors": True,
            "no_color": True,
            "playlistend": max_results,
            # Prefer Android API for reliable chronological feeds
            "extractor_args": {
                "youtube": {
                    "player_client": ["android", "web"],
                    "skip": ["dash", "hls"],
                }
            },
            "http_headers": {
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/131.0.0.0 Safari/537.36"
                ),
            },
            **self._cookie_opts(),
        }

        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                result = ydl.extract_info(url, download=False)

            if not result:
                return []

            entries = result.get("entries", []) or []
            normalized = []
            for entry in entries:
                if entry is None:
                    continue
                item = self._normalize_flat(entry)
                if item and item.get("source_url"):
                    normalized.append(item)

            return normalized

        except Exception as e:
            log.error("yt-dlp channel uploads fetch failed for %s: %s", channel_id, e)
            return []

    def _flat_search(
        self, query: str, max_results: int, sort_by: str
    ) -> List[Dict[str, Any]]:
        """
        Synchronous flat search using yt-dlp.
        Called via asyncio.to_thread for async compatibility.
        """
        import yt_dlp

        ydl_opts = {
            "extract_flat": "in_playlist",  # Fast: skips full page parsing
            "quiet": True,
            "no_warnings": True,
            "ignoreerrors": True,
            "no_color": True,
            # Sort order is embedded in the search URL by yt-dlp
            **self._cookie_opts(),
        }

        # Build search URL with sort parameter
        search_prefix = f"ytsearch{max_results}"
        
        # For date sort, use YouTube's "This month" upload date filter
        # sp=CAISBAgEEAE%253D encodes: sort=date + filter=this_month
        search_term = query
        if sort_by == SORT_DATE:
            # Append YouTube filter for "uploaded this week" to prioritize recent
            # This is embedded in the search URL via yt-dlp
            search_term = f"{query}"
            ydl_opts["extractor_args"] = {
                "youtube:search_sort": ["date"],
            }

        search_url = f"{search_prefix}:{search_term}"

        log.info("yt-dlp flat search: '%s' (max=%d, sort=%s)", query, max_results, sort_by)

        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                result = ydl.extract_info(search_url, download=False)

            if not result:
                return []

            entries = result.get("entries", []) or []
            normalized = []
            for entry in entries:
                if entry is None:
                    continue
                item = self._normalize_flat(entry)
                if item and item.get("source_url"):
                    normalized.append(item)

            log.info("Flat search '%s' returned %d results", query, len(normalized))
            return normalized

        except Exception as e:
            log.error("yt-dlp flat search failed for '%s': %s", query, e)
            return []

    def _normalize_flat(self, entry: Dict[str, Any]) -> Dict[str, Any]:
        """Convert yt-dlp flat entry to internal format."""
        video_id = entry.get("id") or entry.get("url", "")
        if not video_id:
            return {}

        # Build URL — flat entries sometimes only have the ID
        url = entry.get("webpage_url") or entry.get("url", "")
        if url and not url.startswith("http"):
            url = f"https://www.youtube.com/watch?v={video_id}"

        duration = entry.get("duration")
        if duration is None:
            duration = 0.0

        return {
            "source_url": url,
            "source_platform": "youtube",
            "source_title": entry.get("title", "") or "",
            "source_channel": (
                entry.get("uploader")
                or entry.get("channel")
                or entry.get("uploader_id", "")
                or ""
            ),
            "source_channel_url": (
                entry.get("uploader_url")
                or entry.get("channel_url")
                or ""
            ),
            "source_views": int(entry.get("view_count") or 0),
            "source_duration_seconds": float(duration),
            "source_published_at": self._format_date(
                entry.get("upload_date")
                or entry.get("release_date")
                or entry.get("timestamp")
                or entry.get("release_timestamp")
            ),
            "channel_avg_views": 0,
            # Only mark fully enriched if we have BOTH views AND a date
            "_enriched": bool(
                entry.get("view_count")
                and (
                    entry.get("upload_date")
                    or entry.get("release_date")
                    or entry.get("timestamp")
                    or entry.get("release_timestamp")
                )
            ),
        }

    # -------------------------------------------------------------------
    # Phase 2: Background Enrichment
    # -------------------------------------------------------------------

    async def enrich_candidates(
        self,
        candidates: List[Dict[str, Any]],
        max_workers: Optional[int] = None,
        delay: Optional[float] = None,
        on_progress: Optional[callable] = None,
        use_youtube_api: bool = True,
    ) -> List[Dict[str, Any]]:
        """
        Fetch full metadata (view_count, upload_date, etc.) for each candidate.
        
        Uses YouTube Data API v3 for fast batch enrichment (50 videos per call).
        Falls back to yt-dlp if API key not available.
        
        Returns updated candidates list.
        """
        # Split into need-enrichment vs already-enriched
        need_enrichment = [c for c in candidates if not c.get("_enriched")]
        already_enriched = [c for c in candidates if c.get("_enriched")]

        if not need_enrichment:
            log.info("All %d candidates already enriched", len(candidates))
            return candidates

        # Try YouTube Data API first (fast, free, batch-capable)
        if use_youtube_api:
            try:
                from core.content_manager.youtube_api import get_youtube_client
                yt_client = get_youtube_client()
                
                # Extract video IDs from URLs
                video_ids = []
                id_to_candidate = {}
                for c in need_enrichment:
                    vid = self._extract_video_id(c.get("source_url", ""))
                    if vid:
                        video_ids.append(vid)
                        id_to_candidate[vid] = c
                
                if video_ids:
                    log.info(
                        "YouTube API: Fetching metadata for %d videos (batch 50/call)",
                        len(video_ids),
                    )
                    
                    # Batch fetch (50 per API call)
                    metadata = await yt_client.get_video_metadata(video_ids)
                    
                    enriched_count = 0
                    for vid, meta in metadata.items():
                        c = id_to_candidate.get(vid)
                        if c and meta:
                            c["source_views"] = meta.get("views", c.get("source_views", 0))
                            c["likes"] = meta.get("likes", 0)
                            c["comments"] = meta.get("comments", 0)
                            if meta.get("duration_seconds"):
                                c["source_duration_seconds"] = meta.get("duration_seconds")
                            if meta.get("published_at"):
                                c["source_published_at"] = meta.get("published_at")
                            if meta.get("title"):
                                c["source_title"] = meta.get("title")
                            if meta.get("channel_title"):
                                c["source_channel"] = meta.get("channel_title")
                            c["_enriched"] = True
                            enriched_count += 1
                    
                    log.info("YouTube API: Enriched %d/%d videos", enriched_count, len(video_ids))
                    
                    # Mark unenriched candidates
                    for c in need_enrichment:
                        if not c.get("_enriched"):
                            c["_enriched"] = False  # Mark as attempted
                    
                    # Combine and return
                    return already_enriched + need_enrichment
                    
            except Exception as e:
                log.warning("YouTube API enrichment failed, falling back to yt-dlp: %s", e)
        
        # Fallback: yt-dlp (slow, rate-limited)
        return await self._enrich_candidates_ytdlp(
            candidates, max_workers, delay, on_progress
        )
    
    async def _enrich_candidates_ytdlp(
        self,
        candidates: List[Dict[str, Any]],
        max_workers: Optional[int] = None,
        delay: Optional[float] = None,
        on_progress: Optional[callable] = None,
    ) -> List[Dict[str, Any]]:
        """Fallback yt-dlp enrichment (slow, rate-limited)."""
        workers = max_workers or self.enrich_workers
        sleep_time = delay or self.enrich_delay
        
        need_enrichment = [c for c in candidates if not c.get("_enriched")]
        already_enriched = [c for c in candidates if c.get("_enriched")]

        if not need_enrichment:
            return candidates

        log.info(
            "yt-dlp fallback: Enriching %d candidates, workers=%d, delay=%.1fs",
            len(need_enrichment), workers, sleep_time,
        )

        semaphore = asyncio.Semaphore(workers)
        enriched_count = 0
        total = len(need_enrichment)

        async def enrich_one(candidate: Dict[str, Any]) -> Dict[str, Any]:
            nonlocal enriched_count
            async with semaphore:
                url = candidate.get("source_url", "")
                if not url:
                    return candidate

                for attempt in range(2):
                    try:
                        full_info = await asyncio.to_thread(self._fetch_full_metadata, url)
                        if full_info:
                            candidate.update(full_info)
                            candidate["_enriched"] = True
                            break
                    except Exception as e:
                        if attempt == 0:
                            await asyncio.sleep(2.0)
                        else:
                            log.debug("Enrichment failed for %s: %s", url, e)

                enriched_count += 1
                if on_progress and enriched_count % 50 == 0:
                    on_progress("enriching", f"Enriched {enriched_count}/{total}...")

                await asyncio.sleep(sleep_time)
                return candidate

        tasks = [enrich_one(c) for c in need_enrichment]
        enriched = await asyncio.gather(*tasks, return_exceptions=True)

        result = already_enriched[:]
        for item in enriched:
            if isinstance(item, Exception):
                log.debug("Enrichment task failed: %s", item)
            elif isinstance(item, dict):
                result.append(item)

        log.info("yt-dlp enrichment complete: %d/%d", enriched_count, total)
        return result
    
    def _extract_video_id(self, url: str) -> Optional[str]:
        """Extract YouTube video ID from URL."""
        import re
        if not url:
            return None
        
        # Match various YouTube URL formats
        patterns = [
            r"(?:v=|/v/|youtu\.be/)([a-zA-Z0-9_-]{11})",
            r"(?:embed/)([a-zA-Z0-9_-]{11})",
            r"(?:shorts/)([a-zA-Z0-9_-]{11})",
        ]
        
        for pattern in patterns:
            match = re.search(pattern, url)
            if match:
                return match.group(1)
        
        return None

    def _fetch_full_metadata(self, url: str) -> Optional[Dict[str, Any]]:
        """
        Fetch full video metadata from a single URL.
        Synchronous - called via asyncio.to_thread.
        """
        import yt_dlp

        ydl_opts = {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
            "no_color": True,
            "extract_flat": False,
            "ignoreerrors": True,
            "http_headers": {
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/131.0.0.0 Safari/537.36"
                ),
            },
            **self._cookie_opts(),
        }

        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=False)

            if not info:
                return None

            return {
                "source_title": info.get("title", "") or "",
                "source_views": int(info.get("view_count") or 0),
                "source_duration_seconds": float(info.get("duration") or 0),
                "source_published_at": self._format_date(
                    info.get("upload_date")
                    or info.get("release_date")
                    or info.get("timestamp")
                    or info.get("release_timestamp")
                ),
                "source_channel": (
                    info.get("uploader")
                    or info.get("channel")
                    or ""
                ),
                "source_channel_url": (
                    info.get("uploader_url")
                    or info.get("channel_url")
                    or ""
                ),
                "source_channel_id": info.get("channel_id", ""),
                "likes": int(info.get("like_count") or 0),
                "comments": int(info.get("comment_count") or 0),
            }

        except Exception as e:
            log.debug("Full metadata fetch failed for %s: %s", url, e)
            return None

    # -------------------------------------------------------------------
    # Helpers
    # -------------------------------------------------------------------

    def _dedupe_results(self, results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Remove duplicate results by source_url."""
        seen = set()
        unique = []
        for r in results:
            url = r.get("source_url", "")
            if url and url not in seen:
                seen.add(url)
                unique.append(r)
        return unique

    @staticmethod
    def _format_date(val: Any) -> str:
        """Convert yt-dlp date formats to ISO string."""
        if val is None:
            return ""
        if isinstance(val, (int, float)):
            # Unix timestamp
            try:
                return datetime.fromtimestamp(val, tz=timezone.utc).strftime("%Y-%m-%d")
            except (OSError, ValueError):
                return ""
        if isinstance(val, str):
            # yt-dlp returns dates as "YYYYMMDD"
            if len(val) == 8 and val.isdigit():
                return f"{val[:4]}-{val[4:6]}-{val[6:8]}"
            return val
        return ""
