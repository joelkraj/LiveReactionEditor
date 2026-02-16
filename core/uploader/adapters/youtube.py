"""
YouTube Studio upload adapter — step-by-step Playwright automation.

Navigates YouTube Studio, uploads a video, fills metadata, and schedules
or publishes. Detects intervention states (login, CAPTCHA, 2FA) and pauses
for human resolution.

Each step is idempotent and can be resumed from the last successful step.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import random
import re
import time
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Tuple

from ..human_behavior import random_delay, human_type, human_click, human_navigate
from ..artifacts import capture_screenshot

log = logging.getLogger(__name__)

# Upload step order
STEPS = [
    "navigate",
    "check_login",
    "open_upload",
    "attach_file",
    "wait_processing",
    "fill_title",
    "fill_description",
    "set_thumbnail",
    "set_not_for_kids",
    "advance_to_visibility",
    "set_visibility",
    "submit",
    "confirm",
]


class NeedsIntervention(Exception):
    """Raised when the uploader needs human help."""
    def __init__(self, reason: str, screenshot_path: str = ""):
        self.reason = reason  # needs_login, needs_captcha, needs_2fa, ui_changed
        self.screenshot_path = screenshot_path
        super().__init__(f"Needs intervention: {reason}")


async def upload_video(
    page,
    video_path: str,
    metadata: Dict[str, Any],
    workspace_path: str,
    job_id: str,
    resume_from: Optional[str] = None,
    on_step: Optional[callable] = None,
) -> str:
    """Execute the full YouTube upload flow.

    Args:
        page: Playwright page with logged-in YouTube Studio context
        video_path: Absolute path to the video file
        metadata: Dict with title, description, tags, category, visibility, schedule_time
        workspace_path: For saving artifacts
        job_id: Upload job ID
        resume_from: Step name to resume from (skip earlier steps)
        on_step: Callback(step_name) called before each step

    Returns:
        The YouTube video URL on success.

    Raises:
        NeedsIntervention: When human help is required.
        RuntimeError: On unrecoverable errors.
    """
    title = metadata.get("title", "Untitled")
    description = metadata.get("description", "")
    tags = metadata.get("tags", [])

    # Determine which steps to run
    start_idx = 0
    if resume_from and resume_from in STEPS:
        start_idx = STEPS.index(resume_from)

    for step in STEPS[start_idx:]:
        if on_step:
            on_step(step)
        log.info("Upload step: %s (job=%s)", step, job_id)

        try:
            if step == "navigate":
                await _step_navigate(page)

            elif step == "check_login":
                await _step_check_login(page, workspace_path, job_id)

            elif step == "open_upload":
                await _step_open_upload(page)

            elif step == "attach_file":
                await _step_attach_file(page, video_path)

            elif step == "wait_processing":
                await _step_wait_processing(page)

            elif step == "fill_title":
                await _step_fill_title(page, title)

            elif step == "fill_description":
                await _step_fill_description(page, description)

            elif step == "set_thumbnail":
                await _step_set_thumbnail(page, metadata, workspace_path, job_id)

            elif step == "set_not_for_kids":
                await _step_set_not_for_kids(page)

            elif step == "advance_to_visibility":
                await _step_advance_to_visibility(page)

            elif step == "set_visibility":
                await _step_set_visibility(page, metadata)

            elif step == "submit":
                await _step_submit(page)

            elif step == "confirm":
                return await _step_confirm(page)

        except NeedsIntervention:
            raise
        except Exception as e:
            screenshot = await capture_screenshot(page, workspace_path, job_id, f"error_{step}")
            log.error("Upload step '%s' failed: %s", step, e)
            raise RuntimeError(f"Step '{step}' failed: {e}") from e

    raise RuntimeError("Upload flow completed without confirmation")


# ---------------------------------------------------------------------------
# Resilient selector helpers
# ---------------------------------------------------------------------------

async def _try_selectors(
    page,
    selectors: List[str],
    action: str = "click",
    text: str = "",
    timeout: float = 5000,
    label: str = "element",
) -> bool:
    """Try multiple selectors in order. Returns True if one succeeded.

    action: 'click', 'fill', 'check', 'wait'
    """
    for selector in selectors:
        try:
            loc = page.locator(selector).first
            if await loc.count() == 0:
                continue
            if not await loc.is_visible(timeout=2000):
                continue

            if action == "click":
                await random_delay(0.3, 0.8)
                await loc.click(timeout=timeout)
            elif action == "fill":
                await loc.click(timeout=timeout)
                await random_delay(0.2, 0.4)
                await page.keyboard.press("Control+a")
                await random_delay(0.1, 0.2)
                await page.keyboard.type(text, delay=random.randint(25, 70))
            elif action == "check":
                return True  # just confirm existence
            elif action == "wait":
                await loc.wait_for(state="visible", timeout=timeout)

            log.debug("Selector hit for '%s': %s", label, selector)
            return True
        except Exception as e:
            log.debug("Selector miss for '%s': %s → %s", label, selector, e)
            continue

    log.warning("All selectors failed for '%s': %s", label, selectors)
    return False


async def _get_text_from_selectors(
    page, selectors: List[str], label: str = "text"
) -> Optional[str]:
    """Try selectors and return inner_text of the first match."""
    for selector in selectors:
        try:
            loc = page.locator(selector).first
            if await loc.count() > 0 and await loc.is_visible(timeout=2000):
                return (await loc.inner_text()).strip()
        except Exception:
            continue
    return None


# ---------------------------------------------------------------------------
# Individual steps
# ---------------------------------------------------------------------------

async def _step_navigate(page):
    """Navigate to YouTube Studio."""
    await human_navigate(page, "https://studio.youtube.com")
    await random_delay(1.0, 2.0)

    # Dismiss interstitials (unsupported browser, cookie consent, etc.)
    dismiss_selectors = [
        'text="SKIP TO YOUTUBE STUDIO"',
        'text="Skip to YouTube Studio"',
        'button:has-text("Skip")',
        'text="Got it"',
        'button:has-text("Accept all")',
        '[aria-label="Dismiss"]',
    ]
    for selector in dismiss_selectors:
        try:
            loc = page.locator(selector).first
            if await loc.count() > 0 and await loc.is_visible(timeout=1500):
                await loc.click()
                await random_delay(1.0, 2.0)
                log.info("Dismissed interstitial: %s", selector)
        except Exception:
            pass


async def _step_check_login(page, workspace_path: str, job_id: str):
    """Verify we're logged into YouTube Studio."""
    # Check for Studio-specific elements — expanded selector list
    studio_selectors = [
        '#create-icon',
        '[aria-label="Create"]',
        'ytcp-button#create-icon',
        '#menu-paper-icon-item-1',
        '#dashboard-header',
        'ytcp-button[id="upload-button"]',
        '#upload-icon',
        'text="Channel dashboard"',
        'text="Channel content"',
    ]
    for selector in studio_selectors:
        try:
            loc = page.locator(selector).first
            if await loc.count() > 0:
                log.info("Login verified — YouTube Studio loaded (via %s)", selector)
                return
        except Exception:
            continue

    # Give the page a bit more time to load
    await random_delay(2.0, 4.0)

    # Re-check after extra wait
    for selector in studio_selectors[:4]:
        try:
            loc = page.locator(selector).first
            if await loc.count() > 0:
                log.info("Login verified on retry — YouTube Studio loaded")
                return
        except Exception:
            continue

    # Check for Google login page
    login_indicators = [
        'input[type="email"]',
        'input[type="password"]',
        '#identifierId',
        'text="Sign in"',
        'text="Use your Google Account"',
    ]
    for selector in login_indicators:
        try:
            if await page.locator(selector).count() > 0:
                screenshot = await capture_screenshot(page, workspace_path, job_id, "needs_login")
                raise NeedsIntervention("needs_login", screenshot or "")
        except NeedsIntervention:
            raise
        except Exception:
            continue

    # Check for CAPTCHA
    captcha_indicators = [
        'iframe[src*="recaptcha"]',
        'iframe[src*="captcha"]',
        '#captcha',
        'text="verify you\'re not a robot"',
        'text="verify"',
    ]
    for selector in captcha_indicators:
        try:
            if await page.locator(selector).count() > 0:
                screenshot = await capture_screenshot(page, workspace_path, job_id, "needs_captcha")
                raise NeedsIntervention("needs_captcha", screenshot or "")
        except NeedsIntervention:
            raise
        except Exception:
            continue

    # Check for 2FA
    twofa_indicators = [
        'text="2-Step Verification"',
        'text="Verify it\'s you"',
        '#totpPin',
        'input[aria-label*="code" i]',
        'text="Enter the code"',
    ]
    for selector in twofa_indicators:
        try:
            if await page.locator(selector).count() > 0:
                screenshot = await capture_screenshot(page, workspace_path, job_id, "needs_2fa")
                raise NeedsIntervention("needs_2fa", screenshot or "")
        except NeedsIntervention:
            raise
        except Exception:
            continue

    # If we can't determine state, capture and flag
    screenshot = await capture_screenshot(page, workspace_path, job_id, "ui_unknown")
    raise NeedsIntervention("ui_changed", screenshot or "")


async def _step_open_upload(page):
    """Click the Create > Upload Video button in YouTube Studio."""
    # Click "Create" button — expanded selectors
    create_clicked = await _try_selectors(page, [
        '#create-icon',
        'ytcp-button#create-icon',
        '[aria-label="Create"]',
        'button:has-text("Create")',
        '#create-button',
        'ytcp-icon-button#create-icon',
    ], action="click", label="Create button")

    if not create_clicked:
        # Fallback: try direct URL navigation to upload page
        log.warning("Create button not found — trying direct upload URL")
        await human_navigate(page, "https://studio.youtube.com/channel/UC/videos/upload")
        await random_delay(2.0, 3.0)
        return

    await random_delay(0.5, 1.5)

    # Click "Upload videos" from dropdown
    await _try_selectors(page, [
        'text="Upload videos"',
        'text="Upload video"',
        'tp-yt-paper-item:has-text("Upload videos")',
        'tp-yt-paper-item:has-text("Upload video")',
        '#text-item-0',
        '[test-id="upload-menu-item"]',
    ], action="click", label="Upload videos menu item")

    await random_delay(1.0, 2.0)


async def _step_attach_file(page, video_path: str):
    """Attach the video file via the file input."""
    # Try multiple selectors for the file input
    file_selectors = [
        'input[type="file"]',
        '#content input[type="file"]',
        'ytcp-uploads-file-picker input[type="file"]',
    ]
    for selector in file_selectors:
        try:
            file_input = page.locator(selector).first
            if await file_input.count() > 0:
                await file_input.set_input_files(video_path)
                log.info("File attached: %s", os.path.basename(video_path))
                await random_delay(2.0, 4.0)
                return
        except Exception as e:
            log.debug("File input selector %s failed: %s", selector, e)

    raise RuntimeError("Could not find file input element to attach video")


async def _step_wait_processing(page):
    """Wait for YouTube to process the video enough to continue."""
    log.info("Waiting for YouTube to process upload...")

    title_selectors = [
        '#textbox[aria-label*="title" i]',
        '#textbox[aria-label*="Title" i]',
        'ytcp-social-suggestions-textbox #textbox',
        'ytcp-mention-textbox #textbox',
        '#textbox',
    ]

    for timeout_ms in [60000, 60000, 30000]:
        for selector in title_selectors:
            try:
                await page.wait_for_selector(selector, timeout=timeout_ms)
                await random_delay(1.0, 2.0)
                log.info("Upload processing started — title field available")
                return
            except Exception:
                continue

    raise RuntimeError("Title field never appeared after 2.5 minutes — upload may have failed")


async def _step_fill_title(page, title: str):
    """Fill in the video title."""
    title_selectors = [
        '#textbox[aria-label*="title" i]',
        '#textbox[aria-label*="Title" i]',
        'ytcp-social-suggestions-textbox #textbox',
        'ytcp-mention-textbox[label*="Title" i] #textbox',
    ]

    filled = await _try_selectors(
        page, title_selectors, action="fill", text=title, label="Title field"
    )
    if filled:
        log.info("Title filled: %s", title[:60])
    else:
        # Last resort: find any #textbox and assume first is title
        try:
            first_textbox = page.locator('#textbox').first
            await first_textbox.click()
            await random_delay(0.2, 0.4)
            await page.keyboard.press("Control+a")
            await random_delay(0.1, 0.2)
            await page.keyboard.type(title, delay=random.randint(25, 70))
            log.info("Title filled (fallback): %s", title[:60])
        except Exception as e:
            log.error("Could not fill title: %s", e)
            raise RuntimeError(f"Could not fill title: {e}")

    await random_delay(0.5, 1.0)


async def _step_fill_description(page, description: str):
    """Fill in the video description."""
    if not description:
        log.info("No description to fill — skipping")
        return

    # Description-specific selectors
    desc_selectors = [
        '#textbox[aria-label*="description" i]',
        '#textbox[aria-label*="Description" i]',
        'ytcp-mention-textbox[label*="Description" i] #textbox',
    ]

    filled = await _try_selectors(
        page, desc_selectors, action="fill",
        text=description[:5000], label="Description field",
    )

    if not filled:
        # Fallback: description is usually the second #textbox
        try:
            textboxes = page.locator('#textbox')
            count = await textboxes.count()
            if count >= 2:
                desc_box = textboxes.nth(1)
                await desc_box.click()
                await random_delay(0.2, 0.5)
                await page.keyboard.type(
                    description[:5000], delay=random.randint(8, 30)
                )
                filled = True
        except Exception as e:
            log.warning("Description fallback failed: %s", e)

    if filled:
        log.info("Description filled (%d chars)", min(len(description), 5000))
    else:
        log.warning("Could not fill description — continuing without it")

    await random_delay(0.5, 1.0)


async def _step_set_thumbnail(page, metadata: Dict[str, Any], workspace_path: str, job_id: str):
    """Upload a custom thumbnail for longform videos only.

    Skips silently for shorts or if no thumbnail path is provided.
    If thumbnail_path not in metadata but thumbnail generation fields exist,
    generates thumbnails on the fly (longform only).
    """
    content_type = metadata.get("content_type", "").lower()

    # Only longform gets thumbnails
    if content_type != "longform":
        log.info("Skipping thumbnail — content type is '%s' (longform only)", content_type)
        return

    thumbnail_path = metadata.get("thumbnail_path")

    # Auto-generate if we have the fields but no pre-made thumbnail
    if not thumbnail_path and metadata.get("thumbnail_visual_prompt") and metadata.get("thumbnail_text"):
        log.info("No thumbnail_path — generating thumbnails on the fly...")
        try:
            from ...content_manager.thumbnail_generator import generate_thumbnails
            result = generate_thumbnails(
                content_id=metadata.get("content_id", job_id),
                metadata=metadata,
                video_path=metadata.get("video_path", ""),
                workspace_path=workspace_path,
                num_variants=1,  # just need one for upload
            )
            if result.get("success") and result.get("variants"):
                thumbnail_path = result["variants"][0]["path"]
                log.info("Generated thumbnail: %s", thumbnail_path)
        except Exception as e:
            log.warning("Thumbnail generation failed: %s — continuing without", e)

    if not thumbnail_path or not os.path.isfile(thumbnail_path):
        log.info("No thumbnail available — skipping")
        return

    log.info("Uploading custom thumbnail: %s", os.path.basename(thumbnail_path))

    # YouTube Studio shows a "Upload thumbnail" button in the details page
    upload_clicked = await _try_selectors(page, [
        'button:has-text("Upload thumbnail")',
        'ytcp-button:has-text("Upload thumbnail")',
        '#still-picker-upload-button',
        'button[aria-label*="Upload thumbnail" i]',
        '#thumbnail-upload-button',
        'ytcp-thumbnails-compact-editor-uploader button',
        'ytcp-thumbnails-compact-editor-uploader ytcp-button',
    ], action="click", label="Upload thumbnail button")

    if not upload_clicked:
        # Try finding the thumbnail file input directly (some UI versions)
        thumb_file_selectors = [
            'ytcp-thumbnails-compact-editor-uploader input[type="file"]',
            '#thumbnail-upload-button input[type="file"]',
            'input[type="file"][accept*="image"]',
        ]
        for selector in thumb_file_selectors:
            try:
                loc = page.locator(selector).first
                if await loc.count() > 0:
                    await loc.set_input_files(thumbnail_path)
                    log.info("Thumbnail attached via direct file input")
                    await random_delay(2.0, 3.0)
                    return
            except Exception:
                continue

        log.warning("Could not find thumbnail upload button — skipping")
        return

    await random_delay(0.5, 1.5)

    # After clicking the button, a file input should appear
    thumb_file_selectors = [
        'input[type="file"][accept*="image"]',
        'ytcp-thumbnails-compact-editor-uploader input[type="file"]',
        'input[type="file"]',
    ]
    for selector in thumb_file_selectors:
        try:
            loc = page.locator(selector).last  # use last — video file input is first
            if await loc.count() > 0:
                await loc.set_input_files(thumbnail_path)
                log.info("Thumbnail uploaded: %s", os.path.basename(thumbnail_path))
                await random_delay(2.0, 4.0)
                return
        except Exception as e:
            log.debug("Thumbnail file input %s failed: %s", selector, e)

    log.warning("Thumbnail button clicked but file input not found — skipping")


async def _step_set_not_for_kids(page):
    """Set the 'Not made for kids' radio button."""
    not_for_kids_selectors = [
        'tp-yt-paper-radio-button[name="VIDEO_MADE_FOR_KIDS_NOT_MFK"]',
        '#radioLabel:has-text("No, it\'s not made for kids")',
        'tp-yt-paper-radio-button:has-text("not made for kids")',
        '[name="NOT_MADE_FOR_KIDS"]',
    ]

    clicked = False
    for selector in not_for_kids_selectors:
        try:
            loc = page.locator(selector).first
            if await loc.count() > 0:
                await loc.click()
                await random_delay(0.3, 0.8)

                # Verify selection
                try:
                    aria_checked = await loc.get_attribute("aria-checked")
                    if aria_checked == "true":
                        log.info("Set: Not made for kids (verified)")
                        clicked = True
                        break
                except Exception:
                    pass

                # Try clicking inner label if outer didn't stick
                try:
                    inner = loc.locator('#radioLabel')
                    if await inner.count() > 0:
                        await inner.click()
                        await random_delay(0.3, 0.5)
                except Exception:
                    pass

                clicked = True
                log.info("Set: Not made for kids")
                break
        except Exception:
            continue

    if not clicked:
        # JS fallback — find and click the radio by its name attribute
        try:
            clicked = await page.evaluate("""
                () => {
                    const radios = document.querySelectorAll('tp-yt-paper-radio-button');
                    for (const r of radios) {
                        if (r.getAttribute('name') === 'VIDEO_MADE_FOR_KIDS_NOT_MFK'
                            || (r.innerText || '').toLowerCase().includes('not made for kids')) {
                            r.click();
                            return true;
                        }
                    }
                    return false;
                }
            """)
            if clicked:
                log.info("Set: Not made for kids (JS fallback)")
        except Exception as e:
            log.warning("Not-for-kids JS fallback failed: %s", e)

    if not clicked:
        log.warning("Could not set 'Not made for kids' — may need manual check")

    await random_delay(0.5, 1.0)


async def _step_wait_for_checks(page, max_wait_s: int = 600):
    """Wait for YouTube content checks to complete."""
    start = time.time()
    poll_interval = 5

    log.info("Waiting for YouTube content checks (max %ds)...", max_wait_s)

    while time.time() - start < max_wait_s:
        # Check for completion indicators
        done_selectors = [
            '.progress-label:has-text("complete")',
            '.checks-status:has-text("complete")',
            'text="Checks complete"',
            'text="Copyright"',  # copyright tab means checks ran
        ]
        for sel in done_selectors:
            try:
                loc = page.locator(sel).first
                if await loc.count() > 0:
                    log.info("YouTube checks completed")
                    return
            except Exception:
                pass

        # Check if "Checking X%" is still visible
        try:
            checking_el = page.locator('text=/[Cc]hecking \\d+%/')
            if await checking_el.count() == 0:
                # Also check for spinner/progress bar
                spinner = page.locator('.progress-bar, .checking-progress, ytcp-video-upload-progress')
                if await spinner.count() == 0:
                    log.info("No checking indicators found — assuming complete")
                    return
        except Exception:
            pass

        elapsed = int(time.time() - start)
        if elapsed % 30 == 0 and elapsed > 0:
            log.info("Still waiting for checks... (%ds elapsed)", elapsed)

        await asyncio.sleep(poll_interval)

    log.warning("Checks did not complete within %ds — proceeding anyway", max_wait_s)


async def _step_advance_to_visibility(page):
    """Click through the wizard: Details → Video Elements → Checks → Visibility."""
    next_selectors = [
        '#next-button',
        'ytcp-button#next-button',
        '[aria-label="Next"]',
        'button:has-text("Next")',
        '#step-badge-3',  # direct visibility step badge
    ]

    for step_name in ["Video elements", "Checks", "Visibility"]:
        clicked = await _try_selectors(
            page, next_selectors, action="click", label=f"Next → {step_name}"
        )
        if not clicked:
            log.warning("Could not click Next for '%s' — trying to continue", step_name)

        await random_delay(1.0, 2.5)

        # After landing on Checks, wait for them to finish
        if step_name == "Checks":
            await _step_wait_for_checks(page)


async def _step_set_visibility(page, metadata: Dict[str, Any]):
    """Set video visibility — Public, Unlisted, Private, or Schedule with date/time."""
    visibility = metadata.get("visibility", "public").lower()

    visibility_map = {
        "public": [
            'tp-yt-paper-radio-button[name="PUBLIC"]',
            '#public-radio-button',
            'tp-yt-paper-radio-button:has-text("Public")',
        ],
        "unlisted": [
            'tp-yt-paper-radio-button[name="UNLISTED"]',
            '#unlisted-radio-button',
            'tp-yt-paper-radio-button:has-text("Unlisted")',
        ],
        "private": [
            'tp-yt-paper-radio-button[name="PRIVATE"]',
            '#private-radio-button',
            'tp-yt-paper-radio-button:has-text("Private")',
        ],
        "scheduled": [
            'tp-yt-paper-radio-button[name="SCHEDULE"]',
            '#schedule-radio-button',
            'tp-yt-paper-radio-button:has-text("Schedule")',
        ],
    }

    selectors = visibility_map.get(visibility, visibility_map["public"])
    clicked = await _try_selectors(
        page, selectors, action="click", label=f"Visibility: {visibility}"
    )

    if clicked:
        log.info("Visibility set: %s", visibility)
    else:
        # JS fallback
        try:
            name_map = {
                "public": "PUBLIC", "unlisted": "UNLISTED",
                "private": "PRIVATE", "scheduled": "SCHEDULE",
            }
            yt_name = name_map.get(visibility, "PUBLIC")
            await page.evaluate(f"""
                () => {{
                    const radios = document.querySelectorAll('tp-yt-paper-radio-button');
                    for (const r of radios) {{
                        if (r.getAttribute('name') === '{yt_name}') {{
                            r.click(); return;
                        }}
                    }}
                }}
            """)
            log.info("Visibility set via JS: %s", visibility)
        except Exception as e:
            log.error("Could not set visibility: %s", e)
            raise RuntimeError(f"Could not set visibility to {visibility}: {e}")

    await random_delay(0.5, 1.0)

    # Handle scheduled date/time
    if visibility == "scheduled":
        schedule_time = metadata.get("schedule_time")  # ISO 8601 string
        if schedule_time:
            await _fill_schedule_datetime(page, schedule_time)
        else:
            log.warning("Visibility=scheduled but no schedule_time in metadata")

    await random_delay(0.5, 1.0)


async def _fill_schedule_datetime(page, schedule_time: str):
    """Fill in the schedule date and time pickers in YouTube Studio.

    Args:
        schedule_time: ISO 8601 datetime string, e.g. '2026-02-15T14:00:00-05:00'
    """
    from datetime import datetime as dt

    try:
        # Parse the ISO datetime
        if isinstance(schedule_time, str):
            sched_dt = dt.fromisoformat(schedule_time)
        else:
            sched_dt = schedule_time

        # Format for YouTube's date input: MM/DD/YYYY
        date_str = sched_dt.strftime("%b %d, %Y")  # e.g. "Feb 15, 2026"
        # YouTube time picker uses HH:MM AM/PM
        time_str = sched_dt.strftime("%I:%M %p").lstrip("0")  # e.g. "2:00 PM"
        hour_str = sched_dt.strftime("%I").lstrip("0")  # e.g. "2"
        minute_str = sched_dt.strftime("%M")  # e.g. "00"
        ampm = sched_dt.strftime("%p")  # "AM" or "PM"

        log.info("Setting schedule: date=%s, time=%s", date_str, time_str)

        await random_delay(0.5, 1.5)

        # --- DATE PICKER ---
        # YouTube Studio shows a date input field after clicking Schedule
        date_input_selectors = [
            'ytcp-date-picker input',
            '#datepicker-trigger input',
            'input[aria-label*="date" i]',
            'input[aria-label*="Date" i]',
            'ytcp-date-picker #textbox',
            '#date-picker input',
        ]

        date_filled = False
        for selector in date_input_selectors:
            try:
                loc = page.locator(selector).first
                if await loc.count() > 0 and await loc.is_visible(timeout=3000):
                    await loc.click()
                    await random_delay(0.3, 0.6)
                    await page.keyboard.press("Control+a")
                    await random_delay(0.1, 0.2)
                    await page.keyboard.type(date_str, delay=random.randint(30, 60))
                    await page.keyboard.press("Enter")
                    await random_delay(0.5, 1.0)
                    date_filled = True
                    log.info("Schedule date filled: %s", date_str)
                    break
            except Exception as e:
                log.debug("Date selector %s failed: %s", selector, e)

        if not date_filled:
            # JS fallback: try to find and set date picker value
            try:
                date_filled = await page.evaluate(f"""
                    () => {{
                        // Find the datepicker trigger and click it
                        const trigger = document.querySelector(
                            'ytcp-date-picker #datepicker-trigger, ytcp-date-picker'
                        );
                        if (trigger) {{
                            trigger.click();
                            return true;
                        }}
                        return false;
                    }}
                """)
                if date_filled:
                    await random_delay(0.5, 1.0)
                    # Type into the now-open date field
                    await page.keyboard.type(date_str, delay=random.randint(30, 60))
                    await page.keyboard.press("Enter")
                    await random_delay(0.5, 1.0)
                    log.info("Schedule date filled (JS trigger): %s", date_str)
            except Exception as e:
                log.warning("Date picker JS fallback failed: %s", e)

        if not date_filled:
            log.warning("Could not fill schedule date — video may publish with wrong date")

        # --- TIME PICKER ---
        # YouTube Studio has hour/minute dropdowns or a time input
        time_input_selectors = [
            'ytcp-form-input-container[id*="time"] input',
            'input[aria-label*="time" i]',
            'input[aria-label*="Time" i]',
            '#time-of-day-trigger input',
            'ytcp-datetime-picker input[type="text"]',
        ]

        time_filled = False
        for selector in time_input_selectors:
            try:
                loc = page.locator(selector).first
                if await loc.count() > 0 and await loc.is_visible(timeout=3000):
                    await loc.click()
                    await random_delay(0.3, 0.6)
                    await page.keyboard.press("Control+a")
                    await random_delay(0.1, 0.2)
                    await page.keyboard.type(time_str, delay=random.randint(30, 60))
                    await page.keyboard.press("Enter")
                    await random_delay(0.5, 1.0)
                    time_filled = True
                    log.info("Schedule time filled: %s", time_str)
                    break
            except Exception as e:
                log.debug("Time selector %s failed: %s", selector, e)

        if not time_filled:
            # YouTube often uses separate dropdowns for hour/minute/AM-PM
            # Try to find and interact with them
            try:
                # Look for the time-of-day container
                time_container_selectors = [
                    '#time-of-day-container',
                    'ytcp-datetime-picker',
                    '.time-picker-container',
                ]
                for container_sel in time_container_selectors:
                    container = page.locator(container_sel).first
                    if await container.count() == 0:
                        continue

                    # Find dropdowns within the time container
                    dropdowns = container.locator('select, ytcp-dropdown-trigger, tp-yt-paper-dropdown-menu')
                    dd_count = await dropdowns.count()

                    if dd_count >= 2:
                        # Hour dropdown
                        await dropdowns.nth(0).click()
                        await random_delay(0.3, 0.5)
                        hour_option = page.locator(f'tp-yt-paper-item:has-text("{hour_str}"), option[value="{hour_str}"]').first
                        if await hour_option.count() > 0:
                            await hour_option.click()
                            await random_delay(0.3, 0.5)

                        # Minute dropdown
                        await dropdowns.nth(1).click()
                        await random_delay(0.3, 0.5)
                        # YouTube usually offers 00, 15, 30, 45
                        # Round to nearest available
                        minute_val = int(minute_str)
                        available_minutes = [0, 15, 30, 45]
                        nearest = min(available_minutes, key=lambda x: abs(x - minute_val))
                        nearest_str = f"{nearest:02d}"
                        min_option = page.locator(
                            f'tp-yt-paper-item:has-text("{nearest_str}"), option[value="{nearest_str}"]'
                        ).first
                        if await min_option.count() > 0:
                            await min_option.click()
                            await random_delay(0.3, 0.5)

                        # AM/PM dropdown (if exists as 3rd)
                        if dd_count >= 3:
                            await dropdowns.nth(2).click()
                            await random_delay(0.3, 0.5)
                            ampm_option = page.locator(
                                f'tp-yt-paper-item:has-text("{ampm}"), option[value="{ampm}"]'
                            ).first
                            if await ampm_option.count() > 0:
                                await ampm_option.click()
                                await random_delay(0.3, 0.5)

                        time_filled = True
                        log.info("Schedule time filled via dropdowns: %s:%s %s", hour_str, nearest_str, ampm)
                        break

            except Exception as e:
                log.debug("Time dropdown fallback failed: %s", e)

        if not time_filled:
            log.warning("Could not fill schedule time — video may publish at wrong time")

    except Exception as e:
        log.error("Schedule datetime parsing/filling failed: %s", e)
        raise RuntimeError(f"Failed to set schedule time: {e}")


async def _step_submit(page):
    """Click the Publish/Schedule button, handling popups."""
    submit_selectors = [
        '#done-button',
        'ytcp-button#done-button',
        'ytcp-button:has-text("Publish")',
        'ytcp-button:has-text("Schedule")',
        'ytcp-button:has-text("Save")',
        'text="Publish"',
        'text="Schedule"',
        'text="Save"',
    ]

    clicked = await _try_selectors(
        page, submit_selectors, action="click", label="Submit/Publish button"
    )

    if not clicked:
        raise RuntimeError("Could not find publish/submit button — video was NOT published")

    log.info("Submit clicked")
    await random_delay(2.0, 4.0)

    # Handle popups that may appear after clicking submit
    popup_selectors = [
        'text="Publish anyway"',
        'text="Schedule anyway"',
        'ytcp-button:has-text("Publish anyway")',
        'text="PUBLISH"',
        'text="Yes, publish"',
        'text="Yes, schedule"',
    ]
    for selector in popup_selectors:
        try:
            loc = page.locator(selector).first
            if await loc.count() > 0 and await loc.is_visible(timeout=3000):
                await loc.click()
                log.info("Confirmed popup: %s", selector)
                await random_delay(2.0, 4.0)
                break
        except Exception:
            pass


async def _step_confirm(page) -> str:
    """Wait for upload confirmation and extract the video URL."""
    # Wait for success indicators
    success_selectors = [
        'a[href*="youtu"]',
        'a[href*="youtube.com/video"]',
        'text="Video published"',
        'text="Scheduled"',
        'text="Video scheduled"',
        '.video-url-container a',
        'a.style-scope.ytcp-video-info',
    ]

    for selector in success_selectors:
        try:
            await page.wait_for_selector(selector, timeout=15000)
            break
        except Exception:
            continue

    await random_delay(1.0, 2.0)

    # Strategy 1: Find a direct link
    link_selectors = [
        'a[href*="youtu.be"]',
        'a[href*="youtube.com/video"]',
        'a[href*="studio.youtube.com/video"]',
        '.video-url-container a',
    ]
    for selector in link_selectors:
        try:
            loc = page.locator(selector).first
            if await loc.count() > 0:
                href = await loc.get_attribute("href")
                if href and ("youtu" in href or "video" in href):
                    log.info("Upload confirmed! URL: %s", href)
                    return href
        except Exception:
            continue

    # Strategy 2: Extract video ID from page URL
    try:
        url = page.url
        # Handle studio.youtube.com/video/VIDEO_ID/edit or similar
        import re
        match = re.search(r'/video/([a-zA-Z0-9_-]{11})', url)
        if match:
            video_id = match.group(1)
            video_url = f"https://youtu.be/{video_id}"
            log.info("Upload confirmed (from page URL)! %s", video_url)
            return video_url
    except Exception:
        pass

    # Strategy 3: Extract from page content via JS
    try:
        video_url = await page.evaluate("""
            () => {
                // Look for video ID in any link on the page (studio format)
                const links = document.querySelectorAll('a[href*="/video/"]');
                for (const link of links) {
                    const href = link.getAttribute('href');
                    const match = href.match(/\\/video\\/([a-zA-Z0-9_-]{11})/);
                    if (match) {
                        return 'https://youtu.be/' + match[1];
                    }
                }
                // Also check for youtu.be links
                const ytLinks = document.querySelectorAll('a[href*="youtu"]');
                for (const link of ytLinks) {
                    const href = link.getAttribute('href');
                    if (href && (href.includes('youtu.be') || href.includes('/video/'))) {
                        return href;
                    }
                }
                // Look for video ID in the URL or data attributes
                const match = document.body.innerHTML.match(
                    /(?:youtu\\.be\\/|youtube\\.com\\/video\\/)([a-zA-Z0-9_-]{11})/
                );
                if (match) return 'https://youtu.be/' + match[1];
                return null;
            }
        """)
        if video_url:
            log.info("Upload confirmed (JS extraction)! %s", video_url)
            return video_url
    except Exception:
        pass

    log.warning("Upload may have completed but no URL extracted — verify manually")
    return "uploaded_no_url"
