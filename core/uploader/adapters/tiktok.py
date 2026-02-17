"""
TikTok upload adapter — Playwright automation.

Navigates TikTok, uploads a video, fills metadata, and publishes.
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
    "open_upload",
    "attach_file",
    "wait_upload",
    "fill_caption",
    "add_hashtags",
    "select_cover",
    "set_visibility",
    "post",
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
    """Execute the full TikTok upload flow.

    Args:
        page: Playwright page with logged-in TikTok context
        video_path: Absolute path to the video file (MP4, max 10min)
        metadata: Dict with caption, hashtags, visibility, sounds
        workspace_path: For saving artifacts
        job_id: Upload job ID
        resume_from: Step name to resume from (skip earlier steps)
        on_step: Callback(step_name) called before each step

    Returns:
        The TikTok video URL on success.

    Raises:
        NeedsIntervention: When human help is required.
        RuntimeError: On unrecoverable errors.
    """
    
    caption = metadata.get("caption", "")
    hashtags = metadata.get("hashtags", [])
    visibility = metadata.get("visibility", "public")  # public, private
    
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
        log.info(f"TikTok upload step: {step}")
    
    try:
        # Step 1: Navigate to upload page
        await run_step("navigate")
        await human_navigate(page, "https://www.tiktok.com/upload")
        await random_delay(2, 4)
        
        # Step 2: Check if logged in
        await run_step("check_login")
        login_check = await page.query_selector('text=Log in')
        if login_check:
            screenshot = await capture_screenshot(workspace_path, job_id, "needs_login")
            raise NeedsIntervention("needs_login", screenshot)
        
        # Step 3: Open file picker (handled by Playwright directly)
        await run_step("attach_file")
        
        # Use file chooser to select video
        async with page.expect_file_chooser() as fc_info:
            await human_click(page, "button:has-text('select file'), input[type='file']")
        file_chooser = await fc_info.value
        await file_chooser.set_files(video_path)
        
        # Step 4: Wait for upload to process
        await run_step("wait_upload")
        # Wait for processing indicator to disappear
        await page.wait_for_selector('.upload-progress', state='hidden', timeout=300000)
        await random_delay(2, 4)
        
        # Step 5: Fill caption
        await run_step("fill_caption")
        caption_box = await page.query_selector('div[contenteditable="true"]')
        if caption_box:
            await human_type(page, caption_box, caption)
        await random_delay(1, 2)
        
        # Step 6: Add hashtags
        await run_step("add_hashtags")
        if hashtags:
            hashtag_text = " ".join([f"#{tag}" for tag in hashtags])
            await human_type(page, caption_box, f"\n{hashtag_text}")
        await random_delay(1, 2)
        
        # Step 7: Select cover (optional)
        await run_step("select_cover")
        # TikTok allows selecting a cover frame - could be automated
        await random_delay(1, 2)
        
        # Step 8: Set visibility
        await run_step("set_visibility")
        if visibility == "private":
            # Click on public/private toggle if needed
            private_btn = await page.query_selector('text=Private')
            if private_btn:
                await human_click(page, private_btn)
        await random_delay(1, 2)
        
        # Step 9: Post
        await run_step("post")
        post_btn = await page.query_selector('button:has-text("Post"), div[role="button"]:has-text("Post")')
        if post_btn:
            await human_click(page, post_btn)
        
        # Wait for success
        await page.wait_for_selector('.upload-success, .video-success', timeout=30000)
        
        # Get the video URL
        video_url = page.url
        log.info(f"TikTok upload success: {video_url}")
        
        return video_url
        
    except NeedsIntervention:
        raise
    except Exception as e:
        screenshot = await capture_screenshot(workspace_path, job_id, "error")
        log.error(f"TikTok upload failed: {e}")
        raise RuntimeError(f"TikTok upload failed: {e}") from e


# Standalone function for direct calls
async def tiktok_upload(
    browser,
    video_path: str,
    metadata: Dict[str, Any],
    workspace_path: str,
    profile: str = "default",
) -> str:
    """Upload a video to TikTok.
    
    Args:
        browser: Playwright browser
        video_path: Path to video file
        metadata: Video metadata (caption, hashtags, etc.)
        workspace_path: Workspace for artifacts
        profile: Profile name to use
        
    Returns:
        TikTok video URL
    """
    from ..profiles import get_profile
    
    context = await get_profile(browser, "tiktok", profile)
    page = await context.new_page()
    
    try:
        result = await upload_video(
            page=page,
            video_path=video_path,
            metadata=metadata,
            workspace_path=workspace_path,
            job_id=f"tiktok_{int(time.time())}"
        )
        return result
    finally:
        await page.close()
