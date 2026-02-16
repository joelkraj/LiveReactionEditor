"""
VIP Interceptor — Automatic Source Channel Discovery.

Monitors Tier-1 Reactor channels and extracts source channel references
from their recent video descriptions. Discovered channels are upserted
into `cm_vip_source_channels` for downstream VIP polling.

Workflow:
    1. Fetch recent uploads (last 48h) from each active reactor via yt-dlp
    2. Regex-parse YouTube channel/video URLs from descriptions
    3. Resolve video URLs → source channel ID + name
    4. Upsert into `cm_vip_source_channels` with discovered_via = reactor handle
"""

from __future__ import annotations

import asyncio
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional, Set, Tuple

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# URL Regex Patterns — capture all common YouTube link formats
# ---------------------------------------------------------------------------

# Matches: youtube.com/watch?v=..., youtu.be/..., youtube.com/shorts/...
_RE_VIDEO_URL = re.compile(
    r'(?:https?://)?(?:www\.)?'
    r'(?:youtube\.com/(?:watch\?(?:.*&)?v=|shorts/|live/|embed/)'
    r'|youtu\.be/)'
    r'([\w-]{11})',
    re.IGNORECASE,
)

# Matches: youtube.com/channel/UC..., youtube.com/@handle, youtube.com/c/name
_RE_CHANNEL_URL = re.compile(
    r'(?:https?://)?(?:www\.)?youtube\.com/'
    r'(?:'
    r'channel/(UC[\w-]{22})'        # /channel/UC...
    r'|(@[\w.-]+)'                   # /@handle
    r'|c/([\w.-]+)'                  # /c/custom-name
    r')',
    re.IGNORECASE,
)


# ---------------------------------------------------------------------------
# Interceptor Class
# ---------------------------------------------------------------------------

class VIPInterceptor:
    """
    Scans reactor watchlist channels for source channel references
    and populates the VIP source channel table.
    """

    def __init__(self, db, *, max_videos_per_reactor: int = 20, max_age_hours: int = 168):
        """
        Args:
            db: CMDatabase instance.
            max_videos_per_reactor: How many recent videos to scan per reactor.
            max_age_hours: Only scan videos published within this window (default 7 days).
        """
        self.db = db
        self.max_videos = max_videos_per_reactor
        self.max_age_hours = max_age_hours

    # -----------------------------------------------------------------------
    # Public API
    # -----------------------------------------------------------------------

    async def run(self) -> Dict[str, Any]:
        """
        Full intercept run: scan all active reactors, discover source channels.
        
        Returns summary dict with counts.
        """
        reactors = self.db.list_reactors()
        active = [r for r in reactors if r.get("status") == "active"]
        if not active:
            log.info("VIP Interceptor: no active reactors to scan.")
            return {"reactors_scanned": 0, "channels_discovered": 0, "channels_bumped": 0}

        log.info("VIP Interceptor: scanning %d active reactors", len(active))

        total_discovered = 0
        total_bumped = 0

        for reactor in active:
            handle = reactor["handle"]
            try:
                # Pass full reactor list for cross-reference blocking
                discovered, bumped = await self._scan_reactor(handle, active)
                total_discovered += discovered
                total_bumped += bumped

                # Update last_scanned_at
                self.db.update_reactor(reactor["id"], **{
                    "last_scanned_at": datetime.now(timezone.utc).isoformat(),
                })

                log.info(
                    "VIP Interceptor: %s → %d new, %d bumped",
                    handle, discovered, bumped,
                )
            except Exception as e:
                log.error("VIP Interceptor: failed to scan %s: %s", handle, e)

        summary = {
            "reactors_scanned": len(active),
            "channels_discovered": total_discovered,
            "channels_bumped": total_bumped,
        }
        log.info("VIP Interceptor: complete — %s", summary)
        return summary

    # -----------------------------------------------------------------------
    # Reactor Scanning
    # -----------------------------------------------------------------------

    async def _scan_reactor(
        self, handle: str, all_reactors: List[Dict[str, Any]]
    ) -> Tuple[int, int]:
        """
        Fetch recent videos from a reactor channel, extract source URLs,
        resolve to channels, and upsert.
        
        Blocks channels that belong to competitors (the reactors themselves)
        or their alt channels (via name matching).

        Returns (new_channels, bumped_channels).
        """
        # Step 1: Fetch recent video metadata from the reactor's channel
        videos = await asyncio.to_thread(self._fetch_channel_videos, handle)
        if not videos:
            return 0, 0

        log.info("VIP Interceptor: %s has %d recent videos", handle, len(videos))

        # Step 2: Extract all YouTube URLs from descriptions
        raw_refs = self._extract_refs_from_videos(videos)
        if not raw_refs:
            return 0, 0

        log.info(
            "VIP Interceptor: %s → %d raw URL references found",
            handle, len(raw_refs),
        )

        # Step 3: Resolve video IDs → channel info
        resolved = await self._resolve_refs(raw_refs)

        # Step 4: Filter out competitors and alts
        valid_channels = []
        for ch in resolved:
            if not self._is_blocked(ch, handle, all_reactors):
                valid_channels.append(ch)
            else:
                log.debug("Blocked competitor/alt channel: %s (%s)", ch["channel_name"], ch.get("channel_url"))

        # Step 5: Upsert into DB
        new_count = 0
        bump_count = 0
        for ch in valid_channels:
            result = self.db.add_vip_channel(
                channel_id=ch["channel_id"],
                channel_name=ch["channel_name"],
                channel_url=ch.get("channel_url", ""),
                discovered_via=handle,
            )
            if result is not None:
                new_count += 1
            else:
                bump_count += 1

        return new_count, bump_count

    def _is_blocked(
        self,
        channel_info: Dict[str, str],
        current_reactor_handle: str,
        all_reactors: List[Dict[str, Any]]
    ) -> bool:
        """
        Check if a discovered channel should be blocked.
        
        Blocks if:
        1. It matches the current reactor (Self-reference)
        2. It matches any other reactor in our watchlist
        3. It appears to be an 'Alt' channel (Name contains reactor name + 'Clips'/'VODs' etc)
        4. It's in the research blacklist
        """
        c_url = channel_info.get("channel_url", "").lower()
        c_name = channel_info.get("channel_name", "").lower()
        
        # 4. Check DB blacklist
        blacklist = self.db.list_blacklist(limit=1000)
        for entry in blacklist:
            blocked_url = entry.get("source_url", "").lower()
            blocked_channel = entry.get("source_channel", "").lower()
            if blocked_url in c_url or blocked_channel in c_name:
                log.debug("Blocked (blacklist): %s (%s)", c_name, c_url)
                return True
        
        # 1. Check against all known reactors (Handles & Names)
        for reactor in all_reactors:
            r_handle = reactor["handle"].lower().replace("@", "")
            r_name = reactor["name"].lower()
            
            # Handle match in URL (e.g. youtube.com/@AsmonTV matches @AsmonTV)
            if r_handle in c_url:
                return True
                
            # Name match (strict)
            if r_name == c_name:
                return True
                
            # Alt Channel Detection (Heuristic)
            # If reactor name is in discovered channel name (e.g. "Asmongold" in "Asmongold Clips")
            if r_name in c_name:
                # But allow if it's very distinct? 
                # Actually, safer to block ALL overlaps. 
                # "Asmongold" finding "Asmongold Clips" -> BLOCK
                # "Ludwig" finding "Ludwig VODs" -> BLOCK
                return True

        return False

    # -----------------------------------------------------------------------
    # yt-dlp Channel Video Fetching
    # -----------------------------------------------------------------------

    def _fetch_channel_videos(self, handle: str) -> List[Dict[str, Any]]:
        """
        Fetch recent video metadata from a reactor's channel using yt-dlp.
        Returns list of dicts with 'description', 'title', 'upload_date', 'id'.
        """
        import yt_dlp

        channel_url = f"https://www.youtube.com/{handle}/videos"

        ydl_opts = {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
            "no_color": True,
            "extract_flat": False,        # Need full metadata for descriptions
            "ignoreerrors": True,
            "playlistend": self.max_videos,
            "http_headers": {
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/131.0.0.0 Safari/537.36"
                ),
            },
        }

        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                result = ydl.extract_info(channel_url, download=False)

            if not result:
                return []

            entries = result.get("entries", []) or []
            cutoff = datetime.now(timezone.utc) - timedelta(hours=self.max_age_hours)
            videos = []

            for entry in entries:
                if entry is None:
                    continue

                # Parse upload date
                upload_str = (
                    entry.get("upload_date")
                    or entry.get("release_date")
                    or ""
                )
                if upload_str and len(upload_str) == 8:
                    try:
                        upload_dt = datetime.strptime(upload_str, "%Y%m%d").replace(tzinfo=timezone.utc)
                        if upload_dt < cutoff:
                            continue  # Too old
                    except ValueError:
                        pass

                videos.append({
                    "id": entry.get("id", ""),
                    "title": entry.get("title", ""),
                    "description": entry.get("description", "") or "",
                    "upload_date": upload_str,
                })

            return videos

        except Exception as e:
            log.error("yt-dlp channel fetch failed for %s: %s", handle, e)
            return []

    # -----------------------------------------------------------------------
    # URL Extraction
    # -----------------------------------------------------------------------

    def _extract_refs_from_videos(
        self, videos: List[Dict[str, Any]]
    ) -> List[Dict[str, str]]:
        """
        Parse all YouTube channel/video references from video descriptions.

        Returns list of dicts like:
            { "type": "channel", "channel_id": "UC...", "raw": "..." }
            { "type": "video", "video_id": "abc...", "raw": "..." }
        """
        refs: List[Dict[str, str]] = []
        seen_ids: Set[str] = set()

        for video in videos:
            desc = video.get("description", "")
            if not desc:
                continue

            # Extract direct channel URLs
            for match in _RE_CHANNEL_URL.finditer(desc):
                channel_id = match.group(1)  # UC...
                handle = match.group(2)       # @handle
                custom = match.group(3)       # c/name

                identifier = channel_id or handle or custom
                if identifier and identifier not in seen_ids:
                    seen_ids.add(identifier)
                    refs.append({
                        "type": "channel",
                        "identifier": identifier,
                        "raw": match.group(0),
                    })

            # Extract video URLs (we'll resolve these to channels)
            for match in _RE_VIDEO_URL.finditer(desc):
                video_id = match.group(1)
                if video_id and video_id not in seen_ids:
                    seen_ids.add(video_id)
                    refs.append({
                        "type": "video",
                        "video_id": video_id,
                        "raw": match.group(0),
                    })

        return refs

    # -----------------------------------------------------------------------
    # Resolution: URL refs → channel_id + channel_name
    # -----------------------------------------------------------------------

    async def _resolve_refs(
        self, refs: List[Dict[str, str]]
    ) -> List[Dict[str, str]]:
        """
        Resolve raw URL references to concrete channel information.

        - Channel IDs (UC...) are passed through.
        - @handles and /c/names are resolved via yt-dlp.
        - Video IDs are resolved to their uploader channel.

        Returns list of { channel_id, channel_name, channel_url }.
        """
        resolved: List[Dict[str, str]] = []
        seen_channel_ids: Set[str] = set()

        # Split refs by type for batching
        channel_refs = [r for r in refs if r["type"] == "channel"]
        video_refs = [r for r in refs if r["type"] == "video"]

        # Resolve channel refs
        for ref in channel_refs:
            identifier = ref["identifier"]

            if identifier.startswith("UC") and len(identifier) == 24:
                # Already a channel ID — just need the name
                info = await asyncio.to_thread(
                    self._resolve_channel_url,
                    f"https://www.youtube.com/channel/{identifier}",
                )
                if info and info["channel_id"] not in seen_channel_ids:
                    seen_channel_ids.add(info["channel_id"])
                    resolved.append(info)
            else:
                # Handle or custom name — resolve via the URL
                url = f"https://www.youtube.com/{identifier}"
                info = await asyncio.to_thread(self._resolve_channel_url, url)
                if info and info["channel_id"] not in seen_channel_ids:
                    seen_channel_ids.add(info["channel_id"])
                    resolved.append(info)

        # Resolve video refs (batch with thread pool)
        if video_refs:
            with ThreadPoolExecutor(max_workers=4) as pool:
                loop = asyncio.get_event_loop()
                futures = [
                    loop.run_in_executor(
                        pool,
                        self._resolve_video_to_channel,
                        ref["video_id"],
                    )
                    for ref in video_refs
                ]
                results = await asyncio.gather(*futures, return_exceptions=True)

                for result in results:
                    if isinstance(result, Exception):
                        continue
                    if result and result["channel_id"] not in seen_channel_ids:
                        seen_channel_ids.add(result["channel_id"])
                        resolved.append(result)

        return resolved

    def _resolve_channel_url(self, url: str) -> Optional[Dict[str, str]]:
        """Resolve a channel URL to { channel_id, channel_name, channel_url }."""
        import yt_dlp

        ydl_opts = {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
            "no_color": True,
            "extract_flat": True,
            "playlist_items": "0",       # Don't fetch any videos
            "ignoreerrors": True,
        }

        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=False)

            if not info:
                return None

            channel_id = info.get("channel_id", "")
            if not channel_id:
                return None

            return {
                "channel_id": channel_id,
                "channel_name": (
                    info.get("channel")
                    or info.get("uploader")
                    or info.get("title")
                    or channel_id
                ),
                "channel_url": (
                    info.get("channel_url")
                    or info.get("uploader_url")
                    or url
                ),
            }

        except Exception as e:
            log.debug("Channel resolve failed for %s: %s", url, e)
            return None

    def _resolve_video_to_channel(self, video_id: str) -> Optional[Dict[str, str]]:
        """Resolve a video ID to its uploader's channel info."""
        import yt_dlp

        url = f"https://www.youtube.com/watch?v={video_id}"

        ydl_opts = {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
            "no_color": True,
            "ignoreerrors": True,
            "http_headers": {
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/131.0.0.0 Safari/537.36"
                ),
            },
        }

        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=False)

            if not info:
                return None

            channel_id = info.get("channel_id", "")
            if not channel_id:
                return None

            return {
                "channel_id": channel_id,
                "channel_name": (
                    info.get("uploader")
                    or info.get("channel")
                    or channel_id
                ),
                "channel_url": (
                    info.get("uploader_url")
                    or info.get("channel_url")
                    or ""
                ),
            }

        except Exception as e:
            log.debug("Video-to-channel resolve failed for %s: %s", video_id, e)
            return None
