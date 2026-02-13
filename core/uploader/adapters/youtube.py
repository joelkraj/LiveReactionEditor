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
import time
from datetime import datetime
from typing import Any, Dict, Optional, Tuple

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
# Individual steps
# ---------------------------------------------------------------------------

async def _step_navigate(page):
    """Navigate to YouTube Studio."""
    await human_navigate(page, "https://studio.youtube.com")
    await random_delay(1.0, 2.0)

    # Dismiss "Improve your experience" / unsupported browser interstitial
    try:
        skip_link = page.locator('text="SKIP TO YOUTUBE STUDIO"')
        if await skip_link.count() > 0:
            await skip_link.click()
            await random_delay(1.5, 3.0)
            log.info("Dismissed 'unsupported browser' interstitial")
    except Exception:
        pass


async def _step_check_login(page, workspace_path: str, job_id: str):
    """Verify we're logged into YouTube Studio."""
    # Check for Studio-specific elements
    try:
        # If we can find the studio menu or create button, we're logged in
        await page.wait_for_selector(
            '#create-icon, [aria-label="Create"], ytcp-button#create-icon, #menu-paper-icon-item-1',
            timeout=10000,
        )
        log.info("Login verified — YouTube Studio loaded")
        return
    except Exception:
        pass

    # Check for Google login page
    login_indicators = [
        'input[type="email"]',
        'input[type="password"]',
        '#identifierId',
        'text="Sign in"',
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
        '#captcha',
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
    # Click "Create" button
    create_selectors = [
        '#create-icon',
        '[aria-label="Create"]',
        'ytcp-button#create-icon',
    ]
    for selector in create_selectors:
        try:
            if await page.locator(selector).count() > 0:
                await human_click(page, selector)
                break
        except Exception:
            continue

    await random_delay(0.5, 1.0)

    # Click "Upload videos"
    upload_selectors = [
        'text="Upload videos"',
        'tp-yt-paper-item:has-text("Upload videos")',
        '#text-item-0',
    ]
    for selector in upload_selectors:
        try:
            if await page.locator(selector).count() > 0:
                await human_click(page, selector)
                break
        except Exception:
            continue

    await random_delay(1.0, 2.0)


async def _step_attach_file(page, video_path: str):
    """Attach the video file via the file input."""
    # Find the file input (hidden but accessible)
    file_input = page.locator('input[type="file"]')
    await file_input.set_input_files(video_path)
    log.info("File attached: %s", os.path.basename(video_path))
    await random_delay(2.0, 4.0)


async def _step_wait_processing(page):
    """Wait for YouTube to process the video enough to continue.

    YouTube shows a progress indicator while processing. We need to wait
    until the title field becomes editable.
    """
    log.info("Waiting for YouTube to process upload...")

    # Wait for the title input to appear (means processing started)
    try:
        await page.wait_for_selector(
            '#textbox[aria-label*="title" i], #textbox[aria-label*="Title" i], '
            'ytcp-social-suggestions-textbox #textbox',
            timeout=120000,  # 2 minutes for upload to start
        )
    except Exception:
        # Try alternative: just wait for any textbox
        await page.wait_for_selector('#textbox', timeout=120000)

    await random_delay(1.0, 2.0)
    log.info("Upload processing started — title field available")


async def _step_fill_title(page, title: str):
    """Fill in the video title."""
    # YouTube Studio's title field
    title_selectors = [
        '#textbox[aria-label*="title" i]',
        'ytcp-social-suggestions-textbox #textbox',
    ]

    for selector in title_selectors:
        try:
            element = page.locator(selector).first
            if await element.count() > 0:
                # Clear existing title (YouTube pre-fills with filename)
                await element.click()
                await random_delay(0.2, 0.5)
                await page.keyboard.press("Control+a")
                await random_delay(0.1, 0.3)

                # Type new title
                await page.keyboard.type(title, delay=random.randint(30, 80))
                log.info("Title filled: %s", title[:50])
                await random_delay(0.5, 1.0)
                return
        except Exception as e:
            log.debug("Title selector %s failed: %s", selector, e)

    log.warning("Could not find title field")


async def _step_fill_description(page, description: str):
    """Fill in the video description."""
    # Description is usually the second textbox
    try:
        textboxes = page.locator('#textbox')
        count = await textboxes.count()

        if count >= 2:
            desc_box = textboxes.nth(1)
            await desc_box.click()
            await random_delay(0.2, 0.5)

            # Type description
            await page.keyboard.type(description[:5000], delay=random.randint(10, 40))
            log.info("Description filled (%d chars)", min(len(description), 5000))
            await random_delay(0.5, 1.0)
        else:
            log.warning("Could not find description textbox (found %d textboxes)", count)
    except Exception as e:
        log.warning("Description fill failed: %s", e)


async def _step_set_not_for_kids(page):
    """Set the 'Not made for kids' radio button and ensure it's selected."""
    try:
        # Wait for the Made for kids section to appear
        await page.wait_for_selector('tp-yt-paper-radio-button[name="VIDEO_MADE_FOR_KIDS_NOT_MFK"]', timeout=5000)
        
        # Click "Not made for kids" radio button
        not_for_kids = page.locator('tp-yt-paper-radio-button[name="VIDEO_MADE_FOR_KIDS_NOT_MFK"]')
        if await not_for_kids.count() > 0:
            # Click the radio button element (not the inner input)
            await not_for_kids.click()
            await random_delay(0.3, 0.8)
            
            # Verify the radio button is actually selected by checking aria-checked
            aria_checked = await not_for_kids.get_attribute("aria-checked")
            if aria_checked != "true":
                # Try clicking the label text directly
                label = not_for_kids.locator('#radioLabel')
                await label.click()
                await random_delay(0.3, 0.8)
                aria_checked = await not_for_kids.get_attribute("aria-checked")
            
            if aria_checked == "true":
                log.info("Set: Not made for kids (radio button is selected)")
            else:
                log.warning("Could not verify Not made for kids selection (aria-checked: %s)", aria_checked)
                
            # Wait a moment for YouTube to register the selection
            await random_delay(0.5, 1.0)
        else:
            log.warning("Could not find Not made for kids radio button")
                
    except Exception as e:
        log.debug("Not-for-kids selector failed: %s", e)


async def _step_wait_for_checks(page, max_wait_s: int = 600):
    """Wait for YouTube content checks to complete (up to max_wait_s seconds).

    The bottom bar shows 'Checking X% ... Y minutes left' while in progress,
    then changes to 'Checks complete' or 'Complete' when done.
    """
    start = time.time()
    poll_interval = 5  # seconds between polls

    log.info("Waiting for YouTube content checks to complete (max %ds)...", max_wait_s)

    while time.time() - start < max_wait_s:
        # Check for "Complete" or "Checks complete" in the progress bar text
        try:
            progress_text = await page.locator('.progress-label, .checks-status, .left-actions').inner_text()
            progress_lower = progress_text.lower()
            if "complete" in progress_lower and "checking" not in progress_lower:
                log.info("YouTube checks completed: %s", progress_text.strip())
                return
        except Exception:
            pass

        # Also try looking at the bottom bar that shows "Checking X%"
        try:
            bottom_bar = await page.locator('.upload-status, .progress-status-text').inner_text()
            bar_lower = bottom_bar.lower()
            if "complete" in bar_lower and "checking" not in bar_lower:
                log.info("YouTube checks completed (bottom bar): %s", bottom_bar.strip())
                return
        except Exception:
            pass

        # Broad check: look for any element containing "Checking" text
        try:
            checking_el = page.locator('text=/Checking \\d+%/')
            if await checking_el.count() == 0:
                # No "Checking X%" text found — checks may be done
                log.info("No 'Checking' progress indicator found — assuming checks complete")
                return
        except Exception:
            pass

        elapsed = int(time.time() - start)
        if elapsed % 30 == 0 and elapsed > 0:
            log.info("Still waiting for checks... (%ds elapsed)", elapsed)

        await asyncio.sleep(poll_interval)

    log.warning("YouTube checks did not complete within %ds — proceeding anyway", max_wait_s)


async def _step_advance_to_visibility(page):
    """Click through the upload wizard to the Visibility step.

    YouTube Studio has a multi-step wizard: Details → Video Elements → Checks → Visibility.
    We need to click "Next" multiple times.
    """
    for step_name in ["Video elements", "Checks", "Visibility"]:
        try:
            next_btn = page.locator('#next-button, [aria-label="Next"]').first
            await random_delay(0.5, 1.0)
            await next_btn.click()
            await random_delay(1.0, 2.0)
            log.info("Advanced to: %s", step_name)
        except Exception as e:
            log.debug("Advance step failed: %s", e)

        # After landing on the Checks step, wait for checks to finish
        if step_name == "Checks":
            await _step_wait_for_checks(page)


async def _step_set_visibility(page, metadata: Dict[str, Any]):
    """Set video visibility — Public, Unlisted, Private, or Schedule."""
    visibility = metadata.get("visibility", "public").lower()

    if visibility == "public":
        try:
            public_radio = page.locator('tp-yt-paper-radio-button[name="PUBLIC"]')
            if await public_radio.count() > 0:
                await public_radio.click()
                log.info("Visibility: Public")
        except Exception:
            pass

    elif visibility == "unlisted":
        try:
            unlisted_radio = page.locator('tp-yt-paper-radio-button[name="UNLISTED"]')
            if await unlisted_radio.count() > 0:
                await unlisted_radio.click()
                log.info("Visibility: Unlisted")
        except Exception:
            pass

    elif visibility == "private":
        try:
            private_radio = page.locator('tp-yt-paper-radio-button[name="PRIVATE"]')
            if await private_radio.count() > 0:
                await private_radio.click()
                log.info("Visibility: Private")
        except Exception:
            pass

    elif visibility == "scheduled":
        # Click Schedule radio, then set date/time
        try:
            schedule_radio = page.locator('tp-yt-paper-radio-button[name="SCHEDULE"]')
            if await schedule_radio.count() > 0:
                await schedule_radio.click()
                await random_delay(0.5, 1.0)
                # Date/time pickers would need further implementation
                log.info("Visibility: Scheduled (date picker requires manual setup)")
        except Exception:
            pass

    await random_delay(0.5, 1.0)


async def _step_submit(page):
    """Click the Publish/Schedule button, handling the 'still checking' popup."""
    submit_selectors = [
        '#done-button',
        'ytcp-button#done-button',
        'text="Publish"',
        'text="Schedule"',
        'text="Save"',
    ]

    for selector in submit_selectors:
        try:
            btn = page.locator(selector).first
            if await btn.count() > 0:
                await random_delay(1.0, 2.0)
                await btn.click()
                log.info("Submit clicked")
                await random_delay(2.0, 4.0)

                # Handle "We're still checking your content" popup
                try:
                    publish_anyway = page.locator('text="Publish anyway"')
                    if await publish_anyway.count() > 0:
                        await publish_anyway.click()
                        log.info("Clicked 'Publish anyway' on still-checking popup")
                        await random_delay(2.0, 4.0)
                except Exception:
                    pass

                return
        except Exception:
            continue

    log.error("Could not find publish/submit button — video was NOT published")
    raise RuntimeError("Could not find publish/submit button — video was NOT published")


async def _step_confirm(page) -> str:
    """Wait for upload confirmation and extract the video URL.

    Returns the YouTube video URL.
    """
    # Wait for the "Video published" or success dialog
    try:
        await page.wait_for_selector(
            'a[href*="youtu"], a[href*="youtube.com/video"], '
            'text="Video published", text="Scheduled"',
            timeout=30000,
        )
    except Exception:
        pass

    await random_delay(1.0, 2.0)

    # Try to extract video URL
    try:
        link = page.locator('a[href*="youtu.be"], a[href*="youtube.com/video"]').first
        if await link.count() > 0:
            href = await link.get_attribute("href")
            if href:
                log.info("Upload confirmed! Video URL: %s", href)
                return href
    except Exception:
        pass

    # Fallback: check for video ID in the page
    try:
        url = page.url
        if "youtube.com/video/" in url:
            video_id = url.split("/video/")[1].split("/")[0]
            video_url = f"https://youtu.be/{video_id}"
            log.info("Upload confirmed (from URL)! %s", video_url)
            return video_url
    except Exception:
        pass

    # If we got here, the upload likely succeeded but we couldn't extract the URL
    # Take a screenshot for manual verification
    log.warning("Upload may have completed but no URL was extracted — verify manually")
    return "uploaded_no_url"


# Need random for typing delays
import random
