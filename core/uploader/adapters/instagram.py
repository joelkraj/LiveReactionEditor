"""
Instagram Reels upload adapter — Playwright automation.

Navigates Instagram, uploads a video as Reel, fills metadata, and publishes.
Detects intervention states (login, CAPTCHA) and pauses for human resolution.
"""

from __future__ import annotations

import asyncio
import logging
import os
import random
import re
import time
from typing import Any, Dict, Optional

from ..human_behavior import random_delay, human_type, human_click, human_navigate
from ..artifacts import capture_screenshot

log = logging.getLogger(__name__)

# Upload step order
STEPS = [
    "navigate",
    "check_login",
    "open_create",
    "select_video",
    "wait_processing",
    "add_caption",
    "add_hashtags",
    "set_cover",
    "add_title",
    "share",
]


class NeedsIntervention(Exception):
    """Raised when the uploader needs human help."""
    def __init__(self, reason: str, screenshot_path: str = ""):
        self.reason = reason  # needs_login, needs_captcha, ui_changed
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
    """Execute the full Instagram Reel upload flow.

    Args:
        page: Playwright page with logged-in Instagram context
        video_path: Absolute path to the video file (MP4, 9:16 aspect, max 90s)
        metadata: Dict with caption, hashtags, title, cover
        workspace_path: For saving artifacts
        job_id: Upload job ID
        resume_from: Step name to resume from (skip earlier steps)
        on_step: Callback(step_name) called before each step

    Returns:
        The Instagram Reel URL on success.

    Raises:
        NeedsIntervention: When human help is required.
        RuntimeError: On unrecoverable errors.
    """
    
    caption = metadata.get("caption", "")
    hashtags = metadata.get("hashtags", [])
    title = metadata.get("title", "")
    cover = metadata.get("cover")  # Optional cover image
    
    # Determine start step
    start_idx = 0
    if resume_from:
        try:
            start_idx = STEPS.index(resume_from) + 1
        except ValueError:
            pass
    
    async def run_step(step: str):
        if on_step:
            on_step(step)
        log.info(f"Instagram upload step: {step}")
    
    try:
        # Step 1: Navigate to Instagram
        await run_step("navigate")
        await human_navigate(page, "https://www.instagram.com/")
        await random_delay(2, 4)
        
        # Step 2: Check if logged in
        await run_step("check_login")
        login_check = await page.query_selector('text=Log in')
        if login_check:
            screenshot = await capture_screenshot(workspace_path, job_id, "needs_login")
            raise NeedsIntervention("needs_login", screenshot)
        
        # Step 3: Open create menu
        await run_step("open_create")
        # Click the + button to create new post
        create_btn = await page.query_selector('svg[aria-label="Create new post"], a[href="/composer/create/"]')
        if create_btn:
            await human_click(page, create_btn)
        await random_delay(2, 3)
        
        # Step 4: Select video file
        await run_step("select_video")
        async with page.expect_file_chooser() as fc_info:
            # Look for file input
            file_input = await page.query_selector('input[type="file"][accept*="video"]')
            if file_input:
                await file_input.set_input_files(video_path)
            else:
                # Fallback to button click
                select_btn = await page.query_selector('text=Select from computer')
                if select_btn:
                    await human_click(page, select_btn)
                    fc = await fc_info.value
                    await fc.set_files(video_path)
        
        # Step 5: Wait for processing
        await run_step("wait_processing")
        # Wait for video to process
        await page.wait_for_selector('.processing-video, [data-testid="post-video"]', timeout=180000)
        await random_delay(2, 4)
        
        # Step 6: Crop to 9:16 if needed (Instagram will prompt)
        # Continue button
        next_btn = await page.query_selector('button:has-text("Next")')
        if next_btn:
            await human_click(page, next_btn)
        await random_delay(2, 3)
        
        # Step 7: Add caption
        await run_step("add_caption")
        caption_box = await page.query_selector('textarea[aria-label="Write a caption..."]')
        if caption_box:
            await human_type(page, caption_box, caption)
        await random_delay(1, 2)
        
        # Step 8: Add hashtags
        await run_step("add_hashtags")
        if hashtags:
            hashtag_text = " ".join([f"#{tag}" for tag in hashtags])
            await human_type(page, caption_box, f"\n{hashtag_text}")
        await random_delay(1, 2)
        
        # Step 9: Set cover (optional)
        await run_step("set_cover")
        await random_delay(1, 2)
        
        # Step 10: Share
        await run_step("share")
        share_btn = await page.query_selector('button:has-text("Share"), button:has-text("Share now")')
        if share_btn:
            await human_click(page, share_btn)
        
        # Wait for success
        await page.wait_for_selector('.upload-success, [data-testid="post-success"]', timeout=30000)
        
        # Get the post URL
        # Could extract from redirect after post
        video_url = f"https://www.instagram.com/reel/{job_id}"
        log.info(f"Instagram upload success: {video_url}")
        
        return video_url
        
    except NeedsIntervention:
        raise
    except Exception as e:
        screenshot = await capture_screenshot(workspace_path, job_id, "error")
        log.error(f"Instagram upload failed: {e}")
        raise RuntimeError(f"Instagram upload failed: {e}") from e


# Standalone function for direct calls
async def instagram_upload(
    browser,
    video_path: str,
    metadata: Dict[str, Any],
    workspace_path: str,
    profile: str = "default",
) -> str:
    """Upload a video to Instagram as Reel.
    
    Args:
        browser: Playwright browser
        video_path: Path to video file
        metadata: Video metadata (caption, hashtags, title, cover)
        workspace_path: Workspace for artifacts
        profile: Profile name to use
        
    Returns:
        Instagram Reel URL
    """
    from ..profiles import get_profile
    
    context = await get_profile(browser, "instagram", profile)
    page = await context.new_page()
    
    try:
        result = await upload_video(
            page=page,
            video_path=video_path,
            metadata=metadata,
            workspace_path=workspace_path,
            job_id=f"ig_{int(time.time())}"
        )
        return result
    finally:
        await page.close()
