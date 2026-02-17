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
    """Scrape channel-level analytics from YouTube Studio Advanced Mode.

    Navigates: Overview → click "See more" → Advanced Mode table.
    The Advanced Mode table has a structured "Total" row with reliable
    columns (Views, Watch time, Subscribers, Impressions, CTR, etc.).

    Falls back to overview DOM parsing if Advanced Mode navigation fails.

    Assumes the page is already logged into Studio.
    Returns dict with channel-level metrics.
    """
    from ..uploader.human_behavior import random_delay, human_navigate

    log.info("Scraping channel analytics for account %s", account_id)

    # Navigate to Studio analytics overview
    await human_navigate(page, "https://studio.youtube.com/channel/UC/analytics/tab-overview")
    await random_delay(2.0, 4.0)

    metrics: Dict[str, Any] = {
        "account_id": account_id,
        "scraped_at": datetime.now(timezone.utc).isoformat(),
    }

    # ------------------------------------------------------------------
    # Step 1: Grab overview header metrics (Views / Watch time / Subscribers)
    #         These are the big numbers at the top of the overview page.
    # ------------------------------------------------------------------
    try:
        overview = await _scrape_overview_header(page)
        if overview:
            metrics.update(overview)
            log.info("Overview header metrics: %s", overview)
    except Exception as e:
        log.warning("Overview header scrape failed: %s", e)

    # ------------------------------------------------------------------
    # Step 2: Click "See more" to enter Advanced Mode for richer data
    # ------------------------------------------------------------------
    advanced_ok = False
    try:
        advanced_ok = await _navigate_to_advanced_mode(page)
    except Exception as e:
        log.warning("Advanced Mode navigation failed: %s", e)

    if advanced_ok:
        # Step 3: Enable extra metrics (avg view duration, avg % viewed)
        try:
            await _enable_extra_metrics(page)
        except Exception as e:
            log.debug("Extra metrics toggle failed (non-fatal): %s", e)

        # Step 4: Scrape the Total row from the Advanced Mode table
        try:
            table_data = await _scrape_advanced_mode_table(page)
            if table_data:
                metrics.update(table_data)
                log.info("Advanced Mode table metrics: %s", table_data)
        except Exception as e:
            log.warning("Advanced Mode table scrape failed: %s", e)

        # Step 5: Scrape per-video rows from the same table
        try:
            video_rows = await _scrape_video_rows_from_table(page)
            if video_rows:
                metrics["_video_rows"] = video_rows
                log.info("Per-video rows scraped: %d videos", len(video_rows))
        except Exception as e:
            log.warning("Per-video row scrape failed: %s", e)

    # ------------------------------------------------------------------
    # Fallback: if we got nothing useful, try the old label-based method
    # ------------------------------------------------------------------
    if "views_28d" not in metrics:
        try:
            views_text = await _extract_metric_text(page, "Views")
            if views_text:
                metrics["views_28d"] = _parse_metric_number(views_text)
        except Exception:
            pass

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
    from ..uploader.human_behavior import random_delay, human_navigate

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


async def auto_sync_analytics(
    db,
    workspace_path: str,
    content_id: str,
    youtube_video_id: str,
) -> Dict[str, Any]:
    """
    Automatically sync analytics for a single video after upload.
    
    Called after successful upload to pull fresh analytics.
    """
    log.info(f"Auto-syncing analytics for content {content_id}")
    
    # Get video analytics
    video_metrics = await scrape_video_analytics(
        youtube_video_id=youtube_video_id,
        workspace_path=workspace_path,
    )
    
    if video_metrics:
        # Update content with new analytics
        db.update_content(
            content_id,
            views=video_metrics.get("views", 0),
            likes=video_metrics.get("likes", 0),
            comments=video_metrics.get("comments", 0),
            watch_time=video_metrics.get("watch_time", 0),
            ctr=video_metrics.get("ctr", 0),
            scraped_at=datetime.now(timezone.utc).isoformat(),
        )
        
        # Also update memory with learnings
        from .memory import StrategyMemory
        memory = StrategyMemory(db)
        
        # Get content info
        content = db.get_content(content_id)
        if content:
            classification = {}
            if content.get("classification"):
                try:
                    classification = json.loads(content["classification"])
                except:
                    pass
            
            pillar = classification.get("pillar", classification.get("topic", "drama"))
            
            memory.learn_from_upload(
                pillar=pillar,
                account_id=content.get("account_id", ""),
                views=video_metrics.get("views", 0),
                ctr=video_metrics.get("ctr", 0),
                watch_time=video_metrics.get("watch_time", 0),
                title=content.get("title", ""),
                post_time=content.get("scheduled_at", ""),
            )
        
        log.info(f"Auto-synced analytics for {content_id}: {video_metrics.get('views')} views")
        return {"success": True, "metrics": video_metrics}
    
    return {"success": False, "error": "Failed to scrape analytics"}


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
    from ..uploader.profiles import get_profile_dir, CHROME_USER_AGENT

    accounts = db.get_all_accounts()
    connected = [a for a in accounts if a.get("status") == "connected"]

    if not connected:
        log.warning("No connected accounts for analytics scrape")
        return {"scraped_accounts": 0, "scraped_videos": 0}

    results = {"scraped_accounts": 0, "scraped_videos": 0, "errors": []}

    async with async_playwright() as p:
        for account in connected:
            account_id = account["id"]
            account_name = account.get("name", account_id)
            profile_dir = get_profile_dir(workspace_path, account_id)
            context = None

            try:
                context = await p.chromium.launch_persistent_context(
                    user_data_dir=profile_dir,
                    headless=False,
                    viewport={"width": 1280, "height": 800},
                    user_agent=CHROME_USER_AGENT,
                    args=[
                        "--disable-blink-features=AutomationControlled",
                        "--no-sandbox",
                    ],
                )

                page = context.pages[0] if context.pages else await context.new_page()

                # Set a default navigation timeout to avoid infinite hangs
                page.set_default_timeout(30000)

                # Scrape channel-level metrics
                channel_data = await scrape_channel_analytics(page, account_id)
                results["scraped_accounts"] += 1

                # Extract per-video rows before storing channel metrics
                video_rows = channel_data.pop("_video_rows", [])

                # Store channel-level analytics in DB
                try:
                    ch_metrics = {
                        k: v for k, v in channel_data.items()
                        if k not in ("account_id", "scraped_at")
                    }
                    if not ch_metrics.get("subscribers"):
                        subs = await _scrape_subscriber_count(
                            page, account.get("channel_url", "")
                        )
                        if subs:
                            ch_metrics["subscribers"] = subs
                    db.upsert_channel_analytics(account_id, **ch_metrics)
                except Exception as e:
                    log.warning("Failed to store channel analytics for %s: %s",
                                account_name, e)

                # -----------------------------------------------------------
                # Per-video analytics: match table rows to DB content by title
                # -----------------------------------------------------------
                uploaded = db.get_all_content(status="uploaded")
                account_uploads = [
                    c for c in uploaded
                    if c.get("account_id") == account_id
                    and c.get("youtube_video_id")
                    and c["youtube_video_id"] != "uploaded_no_url"
                ]

                if video_rows and account_uploads:
                    for vrow in video_rows:
                        vtitle = (vrow.get("title") or "").strip()
                        if not vtitle:
                            continue

                        matched_content = _match_video_to_content(
                            vtitle, account_uploads,
                        )

                        if matched_content:
                            try:
                                video_metrics = {
                                    k: v for k, v in vrow.items()
                                    if k != "title"
                                }
                                db.add_analytics(
                                    content_id=matched_content["id"],
                                    youtube_video_id=matched_content["youtube_video_id"],
                                    **video_metrics,
                                )
                                results["scraped_videos"] += 1
                                log.info("Stored per-video analytics: %s → %s",
                                         vtitle[:40], video_metrics)
                            except Exception as e:
                                log.warning("Failed to store video analytics for '%s': %s",
                                            vtitle[:40], e)
                        else:
                            log.debug("No DB match for video row: '%s'", vtitle[:40])

                elif not video_rows:
                    # Fallback: navigate to each video's analytics page
                    for content in account_uploads[:10]:
                        try:
                            video_data = await scrape_video_analytics(
                                page, content["youtube_video_id"],
                            )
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

            except Exception as e:
                log.error("Analytics scrape failed for account %s: %s",
                          account_name, e)
                results["errors"].append(f"{account_name}: {e}")

            finally:
                # Always close context to prevent resource leaks
                if context:
                    try:
                        await context.close()
                    except Exception:
                        pass

    log.info("Analytics scrape complete: %d accounts, %d videos, %d errors",
             results["scraped_accounts"], results["scraped_videos"],
             len(results["errors"]))
    return results


def _match_video_to_content(
    vtitle: str,
    account_uploads: List[Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    """Fuzzy-match a YouTube video title to a content item in the DB."""
    import re

    # Clean the YouTube Studio title - remove duration prefix and whitespace
    # e.g. "0:24\n      \n    \n  \n\n  \n  \n\n  \n  \n\n\n            Cringe Reaction WTF!"
    # -> "Cringe Reaction WTF!"
    vtitle_clean = vtitle
    # Remove leading time patterns like "0:24", "41:47", "1:24"
    vtitle_clean = re.sub(r'^[\d:]+\s*', '', vtitle_clean)
    # Collapse whitespace and strip
    vtitle_clean = ' '.join(vtitle_clean.split()).strip()
    vtitle_lower = vtitle_clean.lower()

    if not vtitle_lower:
        return None

    best_match = None
    best_score = 0

    for content in account_uploads:
        meta_title = ""
        if content.get("metadata"):
            try:
                meta = json.loads(content["metadata"])
                meta_title = meta.get("title", "")
            except (json.JSONDecodeError, TypeError):
                pass

        fname = (content.get("file_name") or "").replace(".mp4", "").replace(".mkv", "").replace(".mov", "")
        meta_lower = meta_title.lower().strip()
        fname_lower = fname.lower().strip()

        # Skip empty content names - they match everything
        if not fname_lower and not meta_lower:
            continue

        score = 0

        # Exact match = highest score
        if vtitle_lower == meta_lower or vtitle_lower == fname_lower:
            score = 100

        # Substring match
        elif (vtitle_lower in meta_lower
                or meta_lower in vtitle_lower
                or vtitle_lower in fname_lower
                or fname_lower in vtitle_lower):
            # Score based on how much of the title matches
            if fname_lower and fname_lower in vtitle_lower:
                score = len(fname_lower) / len(vtitle_lower) * 50
            elif meta_lower and meta_lower in vtitle_lower:
                score = len(meta_lower) / len(vtitle_lower) * 50

        # Word overlap (only as tiebreaker)
        if score == 0:
            vtitle_words = set(w for w in vtitle_lower.split() if len(w) > 3)
            fname_words = set(w for w in fname_lower.split() if len(w) > 3)
            meta_words = set(w for w in meta_lower.split() if len(w) > 3)

            if vtitle_words and fname_words:
                overlap = len(vtitle_words & fname_words)
                if overlap >= min(2, len(vtitle_words)):
                    score = overlap / len(vtitle_words) * 30

            if vtitle_words and meta_words:
                overlap = len(vtitle_words & meta_words)
                if overlap >= min(2, len(vtitle_words)):
                    score = max(score, overlap / len(vtitle_words) * 30)

        if score > best_score:
            best_score = score
            best_match = content

    return best_match


# ---------------------------------------------------------------------------
# Advanced Mode helpers
# ---------------------------------------------------------------------------

async def _scrape_overview_header(page) -> Dict[str, Any]:
    """Scrape the big header numbers from the analytics overview page.

    YouTube Studio overview has yta-latest-activity-card elements, each with:
    - A label (e.g. "Views", "Watch time (hours)", "Subscribers")
    - .metric-value.style-scope.yta-latest-activity-card for the number

    Also scrapes the channel subscriber count shown in the sidebar/header.

    Returns dict with subscribers (total), views_28d, watch_time_hours_28d.
    """
    result: Dict[str, Any] = {}

    # ------------------------------------------------------------------
    # Strategy A: page.evaluate() — yta-latest-activity-card elements
    # ------------------------------------------------------------------
    try:
        cards = await page.evaluate("""
            () => {
                const out = [];
                const cards = document.querySelectorAll(
                    'yta-latest-activity-card'
                );
                for (const card of cards) {
                    const label = (card.innerText || '').trim();
                    const valueEl = card.querySelector(
                        '.metric-value'
                    );
                    const value = valueEl
                        ? valueEl.textContent.trim() : null;
                    out.push({ label, value });
                }
                return out;
            }
        """)

        log.info("Overview cards: %s", cards)

        label_map = {
            "views": "views_28d",
            "watch time (hours)": "watch_time_hours_28d",
            "watch time": "watch_time_hours_28d",
            "subscribers": "subscribers_28d",
        }

        for card in cards:
            label = (card.get("label") or "").lower()
            value = card.get("value")
            if not value:
                continue
            for known_label, key in label_map.items():
                if known_label in label:
                    if "hours" in known_label or key.endswith("hours_28d"):
                        result[key] = _parse_watch_time(value)
                    else:
                        result[key] = _parse_metric_number(value)
                    break

    except Exception as e:
        log.warning("Overview card JS extraction failed: %s", e)

    # ------------------------------------------------------------------
    # Strategy B: Scrape total subscriber count from sidebar/header
    # The channel subscriber count appears as a large number, often in
    # a card or header element separate from the 28d overview cards.
    # ------------------------------------------------------------------
    try:
        subs_total = await page.evaluate("""
            () => {
                // Look for subscriber count in channel header / sidebar
                // Common patterns:
                // 1. yta-latest-activity-card with "Subscribers" label
                //    → .metric-value has the total count
                // 2. Subscriber count in channel banner area
                const cards = document.querySelectorAll(
                    'yta-latest-activity-card'
                );
                for (const card of cards) {
                    const text = (card.innerText || '').toLowerCase();
                    if (text.includes('subscriber')) {
                        const valEl = card.querySelector('.metric-value');
                        if (valEl) return valEl.textContent.trim();
                    }
                }
                // Fallback: look for prominent subscriber display
                const selectors = [
                    '.subscriber-count',
                    '[class*="subscriber"] .metric-value',
                    '[class*="subscriber"] [class*="value"]',
                ];
                for (const sel of selectors) {
                    const el = document.querySelector(sel);
                    if (el) return el.textContent.trim();
                }
                return null;
            }
        """)
        if subs_total:
            parsed = _parse_metric_number(subs_total)
            if parsed and parsed > 0:
                result["subscribers"] = parsed
                log.info("Total subscriber count from overview: %s", parsed)
    except Exception as e:
        log.debug("Subscriber count extraction failed: %s", e)

    return result


async def _navigate_to_advanced_mode(page) -> bool:
    """Click 'See more' on the analytics overview to enter Advanced Mode.

    Returns True if we successfully landed on the Advanced Mode page.
    """
    from ..uploader.human_behavior import random_delay

    # The "See more" link is at the bottom of the chart section
    see_more_selectors = [
        'text="See more"',
        'a:has-text("See more")',
        'button:has-text("See more")',
        '#see-more-link',
        '[class*="see-more"]',
        'text="SEE MORE"',
    ]

    clicked = False
    for sel in see_more_selectors:
        try:
            el = page.locator(sel).first
            if await el.count() > 0 and await el.is_visible():
                await el.click()
                clicked = True
                log.info("Clicked 'See more' using selector: %s", sel)
                break
        except Exception:
            continue

    if not clicked:
        log.warning("Could not find 'See more' link on overview page")
        return False

    # Wait for Advanced Mode page to load
    await random_delay(2.0, 4.0)

    # Verify we're in Advanced Mode — look for the "Advanced mode" heading
    # or the structured table
    try:
        adv_heading = page.locator('text="Advanced mode"')
        table = page.locator('table, [class*="table"], [class*="data-table"]')
        # Also check for the "Total" row which is the summary row
        total_row = page.locator('text="Total"')

        is_advanced = (
            await adv_heading.count() > 0
            or await table.count() > 0
            or await total_row.count() > 0
        )

        if is_advanced:
            log.info("Successfully entered Advanced Mode")
            return True
        else:
            # Sometimes the page needs more time
            await random_delay(2.0, 3.0)
            return (
                await adv_heading.count() > 0
                or await table.count() > 0
                or await total_row.count() > 0
            )
    except Exception:
        return False


async def _enable_extra_metrics(page):
    """Open the Metrics picker in Advanced Mode and enable extra columns.

    YouTube Studio Advanced Mode sidebar has:
    - yta-explore-column-picker-dropdown#metric-picker  (the trigger)
    - Clicking it opens tp-yt-paper-dialog#dialog[aria-label="Metrics"]
    - Inside that dialog: ytcp-checkbox-lit elements with div.label text
    - Close button: ytcp-icon-button#close-button[aria-label="Close"]
    """
    from ..uploader.human_behavior import random_delay

    # ------------------------------------------------------------------
    # Step 1: Click the Metrics dropdown trigger (#metric-picker)
    # ------------------------------------------------------------------
    picker_opened = False

    # Check if the Metrics dialog is already open
    try:
        existing = page.locator(
            'tp-yt-paper-dialog#dialog[aria-label="Metrics"]'
        )
        if await existing.count() > 0 and await existing.is_visible():
            picker_opened = True
            log.info("Metrics dialog already open")
    except Exception:
        pass

    if not picker_opened:
        # Primary: click #metric-picker in the sidebar
        try:
            trigger = page.locator(
                'yta-explore-column-picker-dropdown#metric-picker'
            )
            if await trigger.count() > 0 and await trigger.is_visible():
                await trigger.click()
                picker_opened = True
                log.info("Clicked #metric-picker dropdown trigger")
        except Exception as e:
            log.debug("Failed to click #metric-picker: %s", e)

    if not picker_opened:
        # Fallback: JS click on the #metric-picker element
        try:
            picker_opened = await page.evaluate("""
                () => {
                    const picker = document.querySelector(
                        'yta-explore-column-picker-dropdown#metric-picker'
                    );
                    if (picker) { picker.click(); return true; }
                    // Try the sidebar .column-picker that contains #metric-picker
                    const containers = document.querySelectorAll(
                        '.column-picker.style-scope.yta-explore-sidebar'
                    );
                    for (const c of containers) {
                        const mp = c.querySelector('#metric-picker');
                        if (mp) { mp.click(); return true; }
                    }
                    return false;
                }
            """)
            if picker_opened:
                log.info("Clicked #metric-picker via JS fallback")
        except Exception:
            pass

    if not picker_opened:
        log.warning("Could not open Metrics picker — #metric-picker not found")
        return

    await random_delay(0.8, 1.5)

    # ------------------------------------------------------------------
    # Step 2: Wait for the Metrics dialog to appear
    # ------------------------------------------------------------------
    DIALOG_SEL = 'tp-yt-paper-dialog#dialog[aria-label="Metrics"]'
    try:
        await page.wait_for_selector(DIALOG_SEL, state="visible", timeout=5000)
        log.info("Metrics dialog visible")
    except Exception:
        log.warning("Metrics dialog did not appear after clicking #metric-picker")
        return

    # ------------------------------------------------------------------
    # Step 3: Enable desired metrics via checkboxes inside the dialog
    # ------------------------------------------------------------------
    desired_metrics = [
        "Engaged views",
        "Average view duration",
        "Average percentage viewed",
        "Videos added",
        "Impressions",
        "Impressions click-through rate",
        "Stayed to watch",
        "Unique viewers",
        "Average views per viewer",
        "New viewers",
        "Returning viewers",
        "Casual viewers",
        "Regular viewers",
    ]

    for metric_label in desired_metrics:
        try:
            clicked = await page.evaluate("""
                (label) => {
                    const dialog = document.querySelector(
                        'tp-yt-paper-dialog#dialog[aria-label="Metrics"]'
                    );
                    if (!dialog) return false;
                    const cbs = dialog.querySelectorAll('ytcp-checkbox-lit');
                    for (const cb of cbs) {
                        const labelEl = cb.querySelector(
                            'div.label.style-scope.ytcp-checkbox-lit'
                        ) || cb.querySelector('.label');
                        if (!labelEl) continue;
                        const text = labelEl.textContent.trim();
                        if (text.toLowerCase() === label.toLowerCase()) {
                            if (!cb.hasAttribute('checked')) {
                                cb.click();
                                return true;
                            }
                            return false;   // already checked
                        }
                    }
                    return false;
                }
            """, metric_label)
            if clicked:
                log.debug("Enabled metric: %s", metric_label)
                await random_delay(0.1, 0.3)
        except Exception as e:
            log.debug("Failed to toggle metric %s: %s", metric_label, e)

    # ------------------------------------------------------------------
    # Step 4: Click "Apply" inside the Metrics dialog
    # ------------------------------------------------------------------
    try:
        apply_clicked = await page.evaluate("""
            () => {
                const dialog = document.querySelector(
                    'tp-yt-paper-dialog#dialog[aria-label="Metrics"]'
                );
                if (!dialog) return false;
                // Look for Apply button
                const buttons = dialog.querySelectorAll(
                    'ytcp-button, tp-yt-paper-button, button'
                );
                for (const btn of buttons) {
                    const text = btn.textContent.trim().toLowerCase();
                    if (text === 'apply') {
                        btn.click();
                        return true;
                    }
                }
                // Try #apply-button
                const applyBtn = dialog.querySelector('#apply-button');
                if (applyBtn) { applyBtn.click(); return true; }
                return false;
            }
        """)
        if apply_clicked:
            log.info("Clicked Apply in Metrics dialog")
            await random_delay(2.0, 3.0)
        else:
            # Playwright fallback
            apply_btn = page.locator(
                'tp-yt-paper-dialog#dialog[aria-label="Metrics"] '
                'ytcp-button:has-text("Apply")'
            ).first
            if await apply_btn.count() > 0:
                await apply_btn.click()
                await random_delay(2.0, 3.0)
                log.info("Clicked Apply via Playwright fallback")
            else:
                log.warning("Could not find Apply button in Metrics dialog")
    except Exception as e:
        log.debug("Apply button click failed: %s", e)


async def _scrape_advanced_mode_table(page) -> Dict[str, Any]:
    """Scrape the 'Total' row from the Advanced Mode content table.

    Exact DOM structure (from browser DevTools analysis):
      Table:   yta-explore-table#debug-explore-table
      Headers: yta-explore-table-header-cell → div#header-title.debug-metric-title
      Rows:    yta-explore-table-row  (first row text starts with "Total")
      Values:  .yta-explore.metric-column .value.debug-metric-value

    Returns dict with mapped metric keys.
    """
    from ..uploader.human_behavior import random_delay

    result: Dict[str, Any] = {}

    # Wait for the table to fully render
    try:
        await page.wait_for_selector(
            'yta-explore-table#debug-explore-table', timeout=10000
        )
        log.info("Table yta-explore-table#debug-explore-table is present")
    except Exception:
        log.warning("Table #debug-explore-table not found within 10s")

    await random_delay(1.5, 2.5)

    # ------------------------------------------------------------------
    # Step 1: DOM diagnostic dump — log what is actually on the page
    # ------------------------------------------------------------------
    try:
        diag = await page.evaluate("""
            () => {
                const d = {};
                // Check table exists
                const table = document.querySelector(
                    'yta-explore-table#debug-explore-table'
                );
                d.tableFound = !!table;

                // Count header cells
                const hdrCells = document.querySelectorAll(
                    'yta-explore-table-header-cell'
                );
                d.headerCellCount = hdrCells.length;

                // Get header titles via .debug-metric-title
                d.headerTitles = [];
                hdrCells.forEach(cell => {
                    const titleEl = cell.querySelector(
                        '.debug-metric-title, #header-title'
                    );
                    if (titleEl) {
                        d.headerTitles.push(titleEl.textContent.trim());
                    } else {
                        d.headerTitles.push(
                            '[no .debug-metric-title] raw='
                            + cell.textContent.trim().substring(0, 40)
                        );
                    }
                });

                // Count rows
                const rows = document.querySelectorAll(
                    'yta-explore-table-row'
                );
                d.rowCount = rows.length;

                // First row snippet
                if (rows.length > 0) {
                    const first = rows[0];
                    d.firstRowText = (first.innerText || '')
                        .substring(0, 120);
                    // Count metric columns & values in first row
                    const metricCols = first.querySelectorAll(
                        '.yta-explore.metric-column'
                    );
                    d.firstRowMetricColCount = metricCols.length;

                    const vals = first.querySelectorAll(
                        '.value.debug-metric-value'
                    );
                    d.firstRowValueCount = vals.length;
                    d.firstRowValues = [];
                    vals.forEach(v => {
                        d.firstRowValues.push(v.textContent.trim());
                    });

                    // Also try broader selector
                    const vals2 = first.querySelectorAll(
                        '.debug-metric-value'
                    );
                    d.firstRowDebugMetricCount = vals2.length;
                    d.firstRowDebugMetricValues = [];
                    vals2.forEach(v => {
                        d.firstRowDebugMetricValues.push(
                            v.textContent.trim()
                        );
                    });
                }
                return d;
            }
        """)
        log.info("=== DOM DIAGNOSTIC ===")
        for k, v in diag.items():
            log.info("  %s: %s", k, v)
        log.info("=== END DIAGNOSTIC ===")
    except Exception as e:
        log.warning("DOM diagnostic failed: %s", e)

    # ------------------------------------------------------------------
    # Step 2: Extract headers + Total row values
    # ------------------------------------------------------------------
    try:
        data = await page.evaluate("""
            () => {
                const out = { headers: [], totalValues: [], debug: {} };

                // --- Headers ---
                // Primary: .debug-metric-title inside header cells
                const hdrCells = document.querySelectorAll(
                    'yta-explore-table-header-cell'
                );
                hdrCells.forEach(cell => {
                    const titleEl = cell.querySelector(
                        '.debug-metric-title, #header-title'
                    );
                    if (titleEl) {
                        let t = titleEl.textContent.trim()
                            .replace(/[↓↑▼▲]/g, '').trim();
                        if (t) out.headers.push(t);
                    }
                });
                out.debug.headerCount = out.headers.length;

                // --- Total row ---
                const rows = document.querySelectorAll(
                    'yta-explore-table-row'
                );
                out.debug.rowCount = rows.length;

                // The Total row is typically the FIRST row
                for (const row of rows) {
                    const rowText = (row.innerText || '').trim();
                    if (!rowText.match(/^Total\\b/)) continue;

                    out.debug.totalRowFound = true;
                    out.debug.totalRowTextSnippet =
                        rowText.substring(0, 100);

                    // Strategy A: .value.debug-metric-value
                    // (the exact class combo from DOM analysis)
                    let vals = row.querySelectorAll(
                        '.value.debug-metric-value'
                    );
                    if (vals.length > 0) {
                        vals.forEach(el => {
                            out.totalValues.push(el.textContent.trim());
                        });
                        out.debug.valueStrategy =
                            '.value.debug-metric-value';
                        break;
                    }

                    // Strategy B: just .debug-metric-value
                    vals = row.querySelectorAll('.debug-metric-value');
                    if (vals.length > 0) {
                        vals.forEach(el => {
                            out.totalValues.push(el.textContent.trim());
                        });
                        out.debug.valueStrategy = '.debug-metric-value';
                        break;
                    }

                    // Strategy C: metric-column children
                    const metricCols = row.querySelectorAll(
                        '.yta-explore.metric-column'
                    );
                    if (metricCols.length > 0) {
                        metricCols.forEach(col => {
                            // Inside each metric-column, get the
                            // .value-container > .value element
                            const valEl = col.querySelector(
                                '.value-container .value, .value'
                            );
                            if (valEl) {
                                const t = valEl.textContent.trim();
                                if (t) out.totalValues.push(t);
                            } else {
                                // Last resort: just get text
                                const t = col.textContent.trim();
                                if (t && /[\\d]/.test(t)) {
                                    out.totalValues.push(t);
                                }
                            }
                        });
                        out.debug.valueStrategy = 'metric-column';
                        break;
                    }

                    // Strategy D: split innerText by tab/newline
                    const parts = rowText.split(/[\\t\\n]+/)
                        .map(s => s.trim()).filter(Boolean);
                    // Skip "Total" and any non-numeric prefixes
                    let foundTotal = false;
                    for (const p of parts) {
                        if (p === 'Total') { foundTotal = true; continue; }
                        if (foundTotal && /[\\d]/.test(p)) {
                            out.totalValues.push(p);
                        }
                    }
                    if (out.totalValues.length > 0) {
                        out.debug.valueStrategy = 'innerText-split';
                    }
                    break;
                }

                out.debug.totalValueCount = out.totalValues.length;
                return out;
            }
        """)

        headers = data.get("headers", [])
        total_values = data.get("totalValues", [])
        debug_info = data.get("debug", {})

        log.info("Advanced Mode headers: %s", headers)
        log.info("Advanced Mode totalValues: %s", total_values)
        log.info("Advanced Mode debug: %s", debug_info)

    except Exception as e:
        log.warning("JS evaluation for Advanced Mode table failed: %s", e)
        headers = []
        total_values = []

    # ------------------------------------------------------------------
    # Playwright selector fallback if JS eval got nothing
    # ------------------------------------------------------------------
    if not total_values:
        try:
            total_row = page.locator(
                'yta-explore-table-row:has-text("Total")'
            ).first
            if await total_row.count() > 0:
                # Try .value.debug-metric-value
                value_els = total_row.locator('.value.debug-metric-value')
                count = await value_els.count()
                if count == 0:
                    value_els = total_row.locator('.debug-metric-value')
                    count = await value_els.count()
                for i in range(count):
                    val = (await value_els.nth(i).inner_text()).strip()
                    total_values.append(val)
                log.info("Playwright fallback Total values (%d): %s",
                         count, total_values)
        except Exception as e2:
            log.warning("Playwright fallback also failed: %s", e2)

    # Also try to get headers via Playwright if JS got none
    if not headers:
        try:
            hdr_els = page.locator(
                'yta-explore-table-header-cell .debug-metric-title'
            )
            count = await hdr_els.count()
            if count == 0:
                hdr_els = page.locator(
                    'yta-explore-table-header-cell #header-title'
                )
                count = await hdr_els.count()
            for i in range(count):
                h = (await hdr_els.nth(i).inner_text()).strip()
                h = re.sub(r'[↓↑▼▲]', '', h).strip()
                if h:
                    headers.append(h)
            log.info("Playwright fallback headers (%d): %s",
                     count, headers)
        except Exception:
            pass

    if not total_values:
        log.warning("Could not extract any values from Advanced Mode table")
        return result

    # ------------------------------------------------------------------
    # Map headers → values
    # ------------------------------------------------------------------
    skip_headers = {"Content", "Duration", "Publish date", "", "Video"}
    metric_headers = [
        h for h in headers
        if h not in skip_headers and not h.lower().startswith("video")
    ]

    header_to_key = {
        "Views": ("views_28d", "number"),
        "Watch time (hours)": ("watch_time_hours_28d", "watch_time"),
        "Watch time": ("watch_time_hours_28d", "watch_time"),
        "Subscribers": ("subscribers_28d", "number"),
        "Subscribers gained": ("subscribers_28d", "number"),
        "Impressions": ("impressions_28d", "number"),
        "Impressions click-through rate": ("ctr_28d", "percentage"),
        "Average view duration": ("avg_view_duration_seconds", "duration"),
        "Average percentage viewed": ("avg_percentage_viewed_28d", "percentage"),
        "Engaged views": ("engaged_views_28d", "number"),
        "Videos added": ("videos_added_28d", "number"),
        "Videos published": ("videos_added_28d", "number"),
        "Stayed to watch": ("stayed_to_watch_28d", "percentage"),
        "Unique viewers": ("unique_viewers_28d", "number"),
        "Average views per viewer": ("avg_views_per_viewer_28d", "number"),
        "New viewers": ("new_viewers_28d", "number"),
        "Returning viewers": ("returning_viewers_28d", "number"),
        "Casual viewers": ("casual_viewers_28d", "number"),
        "Regular viewers": ("regular_viewers_28d", "number"),
    }

    if metric_headers:
        for i, header in enumerate(metric_headers):
            if i >= len(total_values):
                break
            raw_value = total_values[i]
            mapping = header_to_key.get(header)
            if not mapping:
                for known, m in header_to_key.items():
                    if (known.lower() in header.lower()
                            or header.lower() in known.lower()):
                        mapping = m
                        break
            if mapping:
                key, parse_type = mapping
                try:
                    if parse_type == "number":
                        result[key] = _parse_metric_number(raw_value)
                    elif parse_type == "watch_time":
                        result[key] = _parse_watch_time(raw_value)
                    elif parse_type == "duration":
                        result[key] = _parse_duration_to_seconds(raw_value)
                    elif parse_type == "percentage":
                        result[key] = _parse_percentage(raw_value)
                except Exception:
                    pass
            else:
                log.debug("Unmapped header '%s' = '%s'", header, raw_value)
    else:
        log.warning(
            "No metric headers found, using positional mapping "
            "for %d values", len(total_values)
        )
        default_keys = [
            ("views_28d", "number"),
            ("watch_time_hours_28d", "watch_time"),
            ("subscribers_28d", "number"),
        ]
        for i, (key, ptype) in enumerate(default_keys):
            if i >= len(total_values):
                break
            raw = total_values[i]
            try:
                if ptype == "number":
                    result[key] = _parse_metric_number(raw)
                elif ptype == "watch_time":
                    result[key] = _parse_watch_time(raw)
            except Exception:
                pass

    log.info("Advanced Mode parsed result: %s", result)
    return result


async def _scrape_video_rows_from_table(page, headers: List[str] = None) -> List[Dict[str, Any]]:
    """Scrape per-video metrics from ALL non-Total rows in Advanced Mode.

    Each yta-explore-table-row has:
    - A video title in the dimension/content column
    - Metric values in .value.debug-metric-value elements

    Args:
        page: Playwright page on Advanced Mode
        headers: Already-extracted metric headers (reuse from Total row scrape)

    Returns list of dicts: [{title, views, watch_time_hours, ...}, ...]
    """
    video_rows: List[Dict[str, Any]] = []

    # Per-video header → key mapping (uses cm_analytics column names)
    header_to_key = {
        "Views": ("views", "number"),
        "Watch time (hours)": ("watch_time_hours", "watch_time"),
        "Watch time": ("watch_time_hours", "watch_time"),
        "Subscribers": ("subscribers_gained", "number"),
        "Subscribers gained": ("subscribers_gained", "number"),
        "Impressions": ("impressions", "number"),
        "Impressions click-through rate": ("ctr", "percentage"),
        "Average view duration": ("avg_view_duration_seconds", "duration"),
        "Average percentage viewed": ("avg_percentage_viewed", "percentage"),
        "Engaged views": ("engaged_views", "number"),
    }

    # Get headers if not provided
    if not headers:
        try:
            headers = await page.evaluate("""
                () => {
                    const out = [];
                    document.querySelectorAll(
                        'yta-explore-table-header-cell'
                    ).forEach(cell => {
                        const el = cell.querySelector(
                            '.debug-metric-title, #header-title'
                        );
                        if (el) out.push(el.textContent.trim());
                    });
                    return out;
                }
            """)
        except Exception:
            headers = []

    skip_headers = {"Content", "Duration", "Publish date", "", "Video"}
    metric_headers = [
        h for h in headers
        if h not in skip_headers and not h.lower().startswith("video")
    ]

    try:
        rows_data = await page.evaluate("""
            () => {
                const rows = document.querySelectorAll(
                    'yta-explore-table-row'
                );
                const out = [];
                for (const row of rows) {
                    const text = (row.innerText || '').trim();
                    // Skip the Total row
                    if (text.match(/^Total\\b/)) continue;
                    // Skip empty rows
                    if (!text) continue;

                    // Get video title from dimension column
                    const titleEl = row.querySelector(
                        '.title-text, .dimension-column .title, '
                        + 'a.video-title, [class*="title"]'
                    );
                    let title = titleEl
                        ? titleEl.textContent.trim() : '';
                    // Fallback: first line of text
                    if (!title) {
                        const lines = text.split('\\n')
                            .map(s => s.trim()).filter(Boolean);
                        title = lines[0] || '';
                    }
                    // Skip if no title
                    if (!title) continue;

                    // Get metric values
                    let vals = row.querySelectorAll(
                        '.value.debug-metric-value'
                    );
                    if (vals.length === 0) {
                        vals = row.querySelectorAll('.debug-metric-value');
                    }
                    const values = [];
                    vals.forEach(v => {
                        values.push(v.textContent.trim());
                    });

                    out.push({ title, values });
                }
                return out;
            }
        """)

        log.info("Per-video rows found: %d", len(rows_data))

        for row in rows_data:
            title = row.get("title", "")
            values = row.get("values", [])
            if not values:
                continue

            video_data: Dict[str, Any] = {"title": title}

            if metric_headers:
                for i, header in enumerate(metric_headers):
                    if i >= len(values):
                        break
                    raw = values[i]
                    mapping = header_to_key.get(header)
                    if not mapping:
                        for known, m in header_to_key.items():
                            if (known.lower() in header.lower()
                                    or header.lower() in known.lower()):
                                mapping = m
                                break
                    if mapping:
                        key, ptype = mapping
                        try:
                            if ptype == "number":
                                video_data[key] = _parse_metric_number(raw)
                            elif ptype == "watch_time":
                                video_data[key] = _parse_watch_time(raw)
                            elif ptype == "duration":
                                video_data[key] = _parse_duration_to_seconds(raw)
                            elif ptype == "percentage":
                                video_data[key] = _parse_percentage(raw)
                        except Exception:
                            pass

            video_rows.append(video_data)
            log.debug("Video row: %s → %s", title[:40],
                      {k: v for k, v in video_data.items() if k != "title"})

    except Exception as e:
        log.warning("Per-video row extraction failed: %s", e)

    return video_rows


# ---------------------------------------------------------------------------
# Metric parsing helpers
# ---------------------------------------------------------------------------

async def _scrape_subscriber_count(page, channel_url: str) -> Optional[int]:
    """Try to scrape subscriber count from the public channel page."""
    if not channel_url:
        return None
    try:
        from ..uploader.human_behavior import random_delay, human_navigate
        await human_navigate(page, channel_url)
        await random_delay(2.0, 3.0)

        # YouTube shows subscriber count in the channel header
        # Try multiple selectors
        for selector in [
            '#subscriber-count',
            'yt-formatted-string#subscriber-count',
            '[id="subscriber-count"]',
        ]:
            el = page.locator(selector).first
            if await el.count() > 0:
                text = await el.inner_text()
                if text:
                    return _parse_metric_number(text.replace(" subscribers", ""))

        # Fallback: look for text containing "subscribers"
        subs_el = page.locator('text=/\\d.*subscribers/i').first
        if await subs_el.count() > 0:
            text = await subs_el.inner_text()
            return _parse_metric_number(text.replace(" subscribers", ""))

    except Exception as e:
        log.debug("Subscriber count scrape failed: %s", e)
    return None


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


def _parse_watch_time(text: str) -> float:
    """Parse a watch time value that may be in hours (e.g., '2.9', '0.7', '15').

    YouTube Studio shows watch time in hours as a decimal number.
    Returns float hours.
    """
    text = text.strip().replace(",", "")
    # Handle K/M suffixes (unlikely for watch time but just in case)
    multiplier = 1.0
    if text.upper().endswith("K"):
        multiplier = 1000.0
        text = text[:-1]
    elif text.upper().endswith("M"):
        multiplier = 1_000_000.0
        text = text[:-1]

    match = re.search(r'[\d.]+', text)
    if match:
        try:
            return float(match.group()) * multiplier
        except ValueError:
            pass
    return 0.0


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
