"""
YouTube Studio Analytics Scraper — Playwright-based metrics extraction.

Navigates YouTube Studio analytics pages for each connected account and
extracts performance metrics without using the YouTube Data API.

Scraped metrics per video:
  - Views, watch time, avg view duration, avg % viewed
  - CTR, likes, comments, subscribers gained

Scraped channel-level:
  - Total views (28d), subscriber count, top videos

Runs as a nightly job or on-demand via cm_api.py.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

log = logging.getLogger(__name__)


async def scrape_channel_analytics(
    page,
    account_id: str,
) -> Dict[str, Any]:
    """Scrape channel-level analytics from YouTube Studio.

    Assumes the page is already logged into Studio.

    Returns dict with channel-level metrics.
    """
    from core.uploader.human_behavior import random_delay, human_navigate

    log.info("Scraping channel analytics for account %s", account_id)

    await human_navigate(page, "https://studio.youtube.com/channel/UC/analytics/tab-overview")
    await random_delay(2.0, 4.0)

    metrics: Dict[str, Any] = {
        "account_id": account_id,
        "scraped_at": datetime.now(timezone.utc).isoformat(),
    }

    # Try to extract overview metrics from the analytics page
    try:
        # Views (28 days) — usually displayed prominently
        views_text = await _extract_metric_text(page, "Views")
        if views_text:
            metrics["views_28d"] = _parse_metric_number(views_text)

        # Watch time
        watch_text = await _extract_metric_text(page, "Watch time")
        if watch_text:
            metrics["watch_time_hours_28d"] = _parse_metric_number(watch_text)

        # Subscribers
        subs_text = await _extract_metric_text(page, "Subscribers")
        if subs_text:
            metrics["subscribers_28d"] = _parse_metric_number(subs_text)

    except Exception as e:
        log.warning("Channel analytics extraction partial failure: %s", e)

    log.info("Channel analytics: %s", {k: v for k, v in metrics.items() if k != "account_id"})
    return metrics


async def scrape_video_analytics(
    page,
    youtube_video_id: str,
) -> Dict[str, Any]:
    """Scrape per-video analytics from YouTube Studio.

    Args:
        page: Playwright page (logged into Studio)
        youtube_video_id: YouTube video ID or URL

    Returns dict with video-level metrics.
    """
    from core.uploader.human_behavior import random_delay, human_navigate

    # Extract video ID from URL if needed
    vid_id = youtube_video_id
    if "youtu" in vid_id:
        # Extract from URL
        match = re.search(r'(?:v=|youtu\.be/|/video/)([a-zA-Z0-9_-]{11})', vid_id)
        if match:
            vid_id = match.group(1)

    log.info("Scraping video analytics for %s", vid_id)

    await human_navigate(
        page,
        f"https://studio.youtube.com/video/{vid_id}/analytics/tab-overview",
    )
    await random_delay(2.0, 4.0)

    metrics: Dict[str, Any] = {
        "youtube_video_id": vid_id,
        "scraped_at": datetime.now(timezone.utc).isoformat(),
    }

    try:
        views_text = await _extract_metric_text(page, "Views")
        if views_text:
            metrics["views"] = _parse_metric_number(views_text)

        watch_text = await _extract_metric_text(page, "Watch time")
        if watch_text:
            metrics["watch_time_hours"] = _parse_metric_number(watch_text)

        avg_dur = await _extract_metric_text(page, "Average view duration")
        if avg_dur:
            metrics["avg_view_duration_seconds"] = _parse_duration_to_seconds(avg_dur)

        avg_pct = await _extract_metric_text(page, "Average percentage viewed")
        if avg_pct:
            metrics["avg_percentage_viewed"] = _parse_percentage(avg_pct)

        ctr_text = await _extract_metric_text(page, "Click-through rate")
        if ctr_text:
            metrics["ctr"] = _parse_percentage(ctr_text)

        likes_text = await _extract_metric_text(page, "Likes")
        if likes_text:
            metrics["likes"] = _parse_metric_number(likes_text)

        comments_text = await _extract_metric_text(page, "Comments")
        if comments_text:
            metrics["comments"] = _parse_metric_number(comments_text)

        subs_text = await _extract_metric_text(page, "Subscribers")
        if subs_text:
            metrics["subscribers_gained"] = _parse_metric_number(subs_text)

    except Exception as e:
        log.warning("Video analytics extraction partial failure: %s", e)

    log.info("Video analytics for %s: %s", vid_id,
             {k: v for k, v in metrics.items()
              if k not in ("youtube_video_id", "scraped_at")})
    return metrics


async def run_analytics_scrape(
    db,
    workspace_path: str,
) -> Dict[str, Any]:
    """Run a full analytics scrape for all connected accounts.

    Scrapes channel-level metrics and per-video metrics for recently
    uploaded content.

    Returns summary dict.
    """
    from playwright.async_api import async_playwright
    from core.uploader.profiles import get_profile_dir, CHROME_USER_AGENT

    accounts = db.get_all_accounts()
    connected = [a for a in accounts if a.get("status") == "connected"]

    if not connected:
        log.warning("No connected accounts for analytics scrape")
        return {"scraped_accounts": 0, "scraped_videos": 0}

    results = {"scraped_accounts": 0, "scraped_videos": 0, "errors": []}

    async with async_playwright() as p:
        for account in connected:
            account_id = account["id"]
            profile_dir = get_profile_dir(workspace_path, account_id)

            try:
                context = await p.chromium.launch_persistent_context(
                    user_data_dir=profile_dir,
                    headless=True,
                    viewport={"width": 1280, "height": 800},
                    user_agent=CHROME_USER_AGENT,
                    args=["--disable-blink-features=AutomationControlled"],
                )

                page = context.pages[0] if context.pages else await context.new_page()

                # Scrape channel-level metrics
                channel_data = await scrape_channel_analytics(page, account_id)
                results["scraped_accounts"] += 1

                # Find uploaded content with YouTube video IDs
                uploaded = db.get_all_content(status="uploaded")
                account_uploads = [
                    c for c in uploaded
                    if c.get("account_id") == account_id
                    and c.get("youtube_video_id")
                    and c["youtube_video_id"] != "uploaded_no_url"
                ]

                for content in account_uploads[:10]:  # cap at 10 per account per scrape
                    try:
                        video_data = await scrape_video_analytics(
                            page, content["youtube_video_id"],
                        )

                        # Store in DB
                        db.add_analytics(
                            content_id=content["id"],
                            youtube_video_id=content["youtube_video_id"],
                            **{k: v for k, v in video_data.items()
                               if k not in ("youtube_video_id", "scraped_at")},
                        )
                        results["scraped_videos"] += 1

                    except Exception as e:
                        log.error("Video analytics failed for %s: %s",
                                  content["file_name"], e)
                        results["errors"].append(str(e))

                await context.close()

            except Exception as e:
                log.error("Analytics scrape failed for account %s: %s",
                          account["name"], e)
                results["errors"].append(f"{account['name']}: {e}")

    log.info("Analytics scrape complete: %d accounts, %d videos",
             results["scraped_accounts"], results["scraped_videos"])
    return results


# ---------------------------------------------------------------------------
# Metric parsing helpers
# ---------------------------------------------------------------------------

async def _extract_metric_text(page, label: str) -> Optional[str]:
    """Try to extract a metric value from the YouTube Studio analytics page.

    Looks for text near a label. YouTube Studio's DOM structure varies,
    so this uses multiple strategies.
    """
    try:
        # Strategy 1: Look for element containing the label text
        label_el = page.locator(f'text="{label}"').first
        if await label_el.count() > 0:
            # Get the parent container and look for a numeric value nearby
            parent = label_el.locator("xpath=..")
            text = await parent.inner_text()
            # Extract the number-like part
            lines = text.strip().split("\n")
            for line in lines:
                line = line.strip()
                if line != label and _looks_like_number(line):
                    return line
    except Exception:
        pass

    try:
        # Strategy 2: aria-label based
        el = page.locator(f'[aria-label*="{label}" i]').first
        if await el.count() > 0:
            return await el.get_attribute("aria-label")
    except Exception:
        pass

    return None


def _looks_like_number(text: str) -> bool:
    """Check if text looks like a metric number (e.g., '1.2K', '45%', '3:42')."""
    cleaned = text.replace(",", "").replace(".", "").replace(":", "")
    cleaned = cleaned.replace("K", "").replace("M", "").replace("B", "")
    cleaned = cleaned.replace("%", "").replace(" ", "").replace("-", "")
    return len(cleaned) > 0 and cleaned[0].isdigit()


def _parse_metric_number(text: str) -> int:
    """Parse a YouTube-style metric number (e.g., '1.2K' → 1200, '3.4M' → 3400000)."""
    text = text.strip().replace(",", "")

    multiplier = 1
    if text.upper().endswith("K"):
        multiplier = 1000
        text = text[:-1]
    elif text.upper().endswith("M"):
        multiplier = 1_000_000
        text = text[:-1]
    elif text.upper().endswith("B"):
        multiplier = 1_000_000_000
        text = text[:-1]

    # Extract first number
    match = re.search(r'[\d.]+', text)
    if match:
        try:
            return int(float(match.group()) * multiplier)
        except ValueError:
            pass
    return 0


def _parse_duration_to_seconds(text: str) -> float:
    """Parse a duration string like '3:42' or '1:23:45' to seconds."""
    parts = text.strip().split(":")
    try:
        if len(parts) == 3:
            return int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])
        elif len(parts) == 2:
            return int(parts[0]) * 60 + int(parts[1])
        elif len(parts) == 1:
            return float(parts[0])
    except ValueError:
        pass
    return 0.0


def _parse_percentage(text: str) -> float:
    """Parse a percentage string like '45.2%' to float."""
    match = re.search(r'[\d.]+', text)
    if match:
        try:
            return float(match.group())
        except ValueError:
            pass
    return 0.0
