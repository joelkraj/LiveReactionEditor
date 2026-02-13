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
    from core.uploader.human_behavior import random_delay, human_navigate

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
                    headless=False,
                    viewport={"width": 1280, "height": 800},
                    user_agent=CHROME_USER_AGENT,
                    args=["--disable-blink-features=AutomationControlled"],
                )

                page = context.pages[0] if context.pages else await context.new_page()

                # Scrape channel-level metrics
                channel_data = await scrape_channel_analytics(page, account_id)
                results["scraped_accounts"] += 1

                # Store channel-level analytics in DB
                try:
                    ch_metrics = {
                        k: v for k, v in channel_data.items()
                        if k not in ("account_id", "scraped_at")
                    }
                    # Try to extract subscriber count from channel page
                    subs = await _scrape_subscriber_count(page, account.get("channel_url", ""))
                    if subs:
                        ch_metrics["subscribers"] = subs
                    db.upsert_channel_analytics(account_id, **ch_metrics)
                except Exception as e:
                    log.warning("Failed to store channel analytics: %s", e)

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
# Advanced Mode helpers
# ---------------------------------------------------------------------------

async def _scrape_overview_header(page) -> Dict[str, Any]:
    """Scrape the big header numbers from the analytics overview page.

    The overview page shows cards like:
        Views      Watch time (hours)    Subscribers
        868        2.9                   —

    Returns dict with views_28d, watch_time_hours_28d, subscribers_28d.
    """
    from core.uploader.human_behavior import random_delay

    result: Dict[str, Any] = {}

    # YouTube Studio overview uses metric cards with a label + value pattern.
    # The cards are typically inside a container with class containing
    # "metric" or "data-label". We try multiple selector strategies.

    # Strategy A: look for the three well-known overview labels and grab
    # the sibling/parent text that contains the numeric value.
    label_map = {
        "Views": "views_28d",
        "Watch time (hours)": "watch_time_hours_28d",
        "Subscribers": "subscribers_28d",
    }

    for label_text, key in label_map.items():
        try:
            # YouTube Studio uses yt-formatted-string and span elements.
            # Look for elements whose text matches the label exactly.
            candidates = page.locator(f'text="{label_text}"')
            count = await candidates.count()
            for i in range(min(count, 3)):
                el = candidates.nth(i)
                # Walk up to the card container and grab all text
                parent = el.locator("xpath=ancestor::*[contains(@class,'metric') or contains(@class,'card') or contains(@class,'data')]")
                if await parent.count() == 0:
                    parent = el.locator("xpath=../..")
                text = await parent.first.inner_text()
                lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
                for ln in lines:
                    if ln != label_text and _looks_like_number(ln):
                        if "hours" in label_text.lower() or key.endswith("hours_28d"):
                            result[key] = _parse_watch_time(ln)
                        else:
                            result[key] = _parse_metric_number(ln)
                        break
                if key in result:
                    break
        except Exception:
            continue

    # Strategy B: aria-label fallback
    if "views_28d" not in result:
        try:
            el = page.locator('[aria-label*="Views" i]').first
            if await el.count() > 0:
                aria = await el.get_attribute("aria-label") or ""
                num = re.search(r'[\d,]+', aria.replace("Views", ""))
                if num:
                    result["views_28d"] = _parse_metric_number(num.group())
        except Exception:
            pass

    return result


async def _navigate_to_advanced_mode(page) -> bool:
    """Click 'See more' on the analytics overview to enter Advanced Mode.

    Returns True if we successfully landed on the Advanced Mode page.
    """
    from core.uploader.human_behavior import random_delay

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
    """Open the column picker in Advanced Mode and enable all desired metrics.

    YouTube Studio Advanced Mode uses custom web components:
    - yta-explore-column-picker-dialog for the picker panel
    - ytcp-checkbox-lit elements with 'checked' attribute for each metric
    - .label inside ytcp-checkbox-lit for the metric name text
    """
    from core.uploader.human_behavior import random_delay

    # Step 1: Open the column picker dialog
    picker_opened = False

    # Check if picker is already visible
    try:
        dialog = page.locator('yta-explore-column-picker-dialog')
        if await dialog.count() > 0 and await dialog.is_visible():
            picker_opened = True
            log.info("Column picker already open")
    except Exception:
        pass

    if not picker_opened:
        # Try various triggers to open the column picker
        # The + circle button in the table header opens it
        trigger_selectors = [
            '#add-metric-button',
            'button[aria-label*="Add" i]',
            'button[aria-label*="metric" i]',
            'button[aria-label*="column" i]',
            '[class*="add-metric"]',
            '[class*="add-column"]',
            'tp-yt-iron-icon-button:has(iron-icon[icon="icons:add"])',
        ]

        for sel in trigger_selectors:
            try:
                el = page.locator(sel).first
                if await el.count() > 0 and await el.is_visible():
                    await el.click()
                    picker_opened = True
                    log.info("Opened column picker with: %s", sel)
                    break
            except Exception:
                continue

    if not picker_opened:
        # JS fallback: find add/plus icon buttons
        try:
            picker_opened = await page.evaluate("""
                () => {
                    const icons = document.querySelectorAll(
                        'iron-icon, yt-icon, tp-yt-iron-icon'
                    );
                    for (const icon of icons) {
                        const attr = icon.getAttribute('icon') || '';
                        if (attr.includes('add') || attr.includes('plus')) {
                            const btn = icon.closest(
                                'button, [role="button"], tp-yt-iron-icon-button'
                            );
                            if (btn) { btn.click(); return true; }
                            icon.click(); return true;
                        }
                    }
                    return false;
                }
            """)
            if picker_opened:
                log.info("Opened column picker via JS icon search")
        except Exception:
            pass

    if not picker_opened:
        log.debug("Could not open column picker dialog")
        return

    await random_delay(0.8, 1.5)

    # Step 2: Wait for dialog to appear
    try:
        await page.wait_for_selector(
            'yta-explore-column-picker-dialog', timeout=5000
        )
    except Exception:
        log.debug("Column picker dialog did not appear")
        return

    # Step 3: Enable desired metrics using page.evaluate() for reliability
    # ytcp-checkbox-lit has 'checked' attribute when selected,
    # .label child div contains the metric name text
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
                        'yta-explore-column-picker-dialog'
                    );
                    if (!dialog) return false;
                    const cbs = dialog.querySelectorAll('ytcp-checkbox-lit');
                    for (const cb of cbs) {
                        const labelEl = cb.querySelector('.label');
                        if (!labelEl) continue;
                        const text = labelEl.textContent.trim();
                        if (text.toLowerCase() === label.toLowerCase()) {
                            if (!cb.hasAttribute('checked')) {
                                cb.click();
                                return true;
                            }
                            return false;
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

    # Step 4: Click "Apply" inside the dialog
    try:
        apply_clicked = await page.evaluate("""
            () => {
                const dialog = document.querySelector(
                    'yta-explore-column-picker-dialog'
                );
                if (!dialog) return false;
                const buttons = dialog.querySelectorAll(
                    'button, ytcp-button, tp-yt-paper-button'
                );
                for (const btn of buttons) {
                    if (btn.textContent.trim().toLowerCase() === 'apply') {
                        btn.click();
                        return true;
                    }
                }
                const applyBtn = dialog.querySelector('#apply-button');
                if (applyBtn) { applyBtn.click(); return true; }
                return false;
            }
        """)
        if apply_clicked:
            log.info("Clicked Apply in column picker")
            await random_delay(2.0, 3.0)
        else:
            # Playwright fallback
            apply_btn = page.locator(
                'yta-explore-column-picker-dialog button:has-text("Apply")'
            ).first
            if await apply_btn.count() > 0:
                await apply_btn.click()
                await random_delay(2.0, 3.0)
                log.info("Clicked Apply via Playwright fallback")
    except Exception as e:
        log.debug("Apply button click failed: %s", e)


async def _scrape_advanced_mode_table(page) -> Dict[str, Any]:
    """Scrape the 'Total' row from the Advanced Mode content table.

    YouTube Studio uses custom web components:
    - yta-explore-table-row for each data row
    - .debug-metric-value inside value-container divs for cell values
    - Column headers in the table header area

    The 'Total' row is the summary row with aggregate metric values.
    Each metric cell contains a .debug-metric-value element with the number.

    Returns dict with mapped metric keys.
    """
    from core.uploader.human_behavior import random_delay

    result: Dict[str, Any] = {}

    # Wait for the table to fully render
    await random_delay(1.5, 2.5)

    # ------------------------------------------------------------------
    # Extract data using page.evaluate() for reliable DOM access
    # ------------------------------------------------------------------
    try:
        data = await page.evaluate("""
            () => {
                const out = { headers: [], totalValues: [], debug: {} };

                // --- 1. Extract metric column headers ---
                // Strategy A: header cells with metric-header class
                let headerCells = document.querySelectorAll(
                    'yta-explore-table-header-cell, '
                    + '[class*="header-cell"][class*="metric"], '
                    + '[class*="metric-header-label"]'
                );
                if (headerCells.length > 0) {
                    headerCells.forEach(cell => {
                        let t = cell.textContent.trim()
                            .replace(/[↓↑▼▲]/g, '').trim();
                        if (t) out.headers.push(t);
                    });
                }

                // Strategy B: header row inner text
                if (out.headers.length === 0) {
                    const headerRows = document.querySelectorAll(
                        'yta-explore-table-header-row, '
                        + '[class*="header-row"], thead tr'
                    );
                    for (const row of headerRows) {
                        const text = row.innerText || '';
                        if (text.includes('Views')) {
                            out.headers = text.split(/[\\t\\n]+/)
                                .map(h => h.trim()
                                    .replace(/[↓↑▼▲]/g, '').trim())
                                .filter(Boolean);
                            break;
                        }
                    }
                }

                // Strategy C: find any sortable header buttons
                if (out.headers.length === 0) {
                    document.querySelectorAll(
                        '[class*="sort"] [class*="label"], '
                        + 'button[class*="header"]'
                    ).forEach(el => {
                        let t = el.textContent.trim()
                            .replace(/[↓↑▼▲]/g, '').trim();
                        if (t) out.headers.push(t);
                    });
                }

                out.debug.headerStrategy = out.headers.length > 0
                    ? 'found' : 'none';
                out.debug.headerCount = out.headers.length;

                // --- 2. Extract Total row values ---
                // The Total row is a yta-explore-table-row whose text
                // starts with "Total". Metric values are in elements
                // with class .debug-metric-value (or .value).

                // Strategy A: yta-explore-table-row
                const rows = document.querySelectorAll(
                    'yta-explore-table-row'
                );
                out.debug.rowCount = rows.length;

                for (const row of rows) {
                    const rowText = (row.innerText || '').trim();
                    if (rowText.startsWith('Total')
                        || rowText.match(/^Total\\b/)) {
                        // Get .debug-metric-value elements
                        const vals = row.querySelectorAll(
                            '.debug-metric-value'
                        );
                        if (vals.length > 0) {
                            vals.forEach(el => {
                                out.totalValues.push(
                                    el.textContent.trim()
                                );
                            });
                            out.debug.valueStrategy = 'debug-metric-value';
                        }
                        // Fallback: .value elements
                        if (out.totalValues.length === 0) {
                            row.querySelectorAll('.value').forEach(el => {
                                const t = el.textContent.trim();
                                if (t && t !== 'Total') {
                                    out.totalValues.push(t);
                                }
                            });
                            out.debug.valueStrategy = 'value-class';
                        }
                        break;
                    }
                }

                // Strategy B: standard tr fallback
                if (out.totalValues.length === 0) {
                    const trs = document.querySelectorAll(
                        'tr, [class*="table-row"]'
                    );
                    for (const row of trs) {
                        const text = (row.textContent || '').trim();
                        if (text.startsWith('Total')) {
                            const vals = row.querySelectorAll(
                                '.debug-metric-value, .value, td'
                            );
                            vals.forEach(el => {
                                const t = el.textContent.trim();
                                if (t && t !== 'Total'
                                    && /[\\d.]/.test(t)) {
                                    out.totalValues.push(t);
                                }
                            });
                            out.debug.valueStrategy = 'tr-fallback';
                            break;
                        }
                    }
                }

                out.debug.totalCount = out.totalValues.length;
                return out;
            }
        """)

        headers = data.get("headers", [])
        total_values = data.get("totalValues", [])
        debug_info = data.get("debug", {})

        log.info("Advanced Mode JS extraction — headers: %s", headers)
        log.info("Advanced Mode JS extraction — totalValues: %s", total_values)
        log.info("Advanced Mode JS extraction — debug: %s", debug_info)

    except Exception as e:
        log.warning("JS evaluation for Advanced Mode table failed: %s", e)
        headers = []
        total_values = []

        # Playwright selector fallback
        try:
            total_row = page.locator(
                'yta-explore-table-row:has-text("Total")'
            ).first
            if await total_row.count() > 0:
                value_els = total_row.locator('.debug-metric-value')
                count = await value_els.count()
                for i in range(count):
                    val = (await value_els.nth(i).inner_text()).strip()
                    total_values.append(val)
                log.info("Playwright fallback Total values: %s", total_values)
        except Exception as e2:
            log.warning("Playwright fallback also failed: %s", e2)

    if not total_values:
        log.warning("Could not extract any values from Advanced Mode table")
        return result

    # ------------------------------------------------------------------
    # Map headers → values
    # ------------------------------------------------------------------
    # Filter out non-metric headers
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
        # Align headers 1:1 with total_values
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
        # No headers — use default YouTube Studio column order:
        # Views, Watch time (hours), Subscribers (the 3 defaults)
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


# ---------------------------------------------------------------------------
# Metric parsing helpers
# ---------------------------------------------------------------------------

async def _scrape_subscriber_count(page, channel_url: str) -> Optional[int]:
    """Try to scrape subscriber count from the public channel page."""
    if not channel_url:
        return None
    try:
        from core.uploader.human_behavior import random_delay, human_navigate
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
