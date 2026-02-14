"""
Persistent browser profile management for Playwright.

Each YouTube account gets its own Chromium user data directory so cookies,
localStorage, and session state persist between runs. This avoids re-login
on every upload attempt.

Profiles live at: workspace/uploader/profiles/youtube/<account_id>/
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Optional

log = logging.getLogger(__name__)

# Modern Chrome user-agent to avoid YouTube's "unsupported browser" interstitial
# Update this periodically to match current stable Chrome version
CHROME_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/133.0.0.0 Safari/537.36"
)


def get_profile_dir(workspace_path: str, account_id: str, platform: str = "youtube") -> str:
    """Get the persistent browser profile directory for an account.

    Creates the directory if it doesn't exist.
    """
    profile_dir = os.path.join(workspace_path, "uploader", "profiles", platform, account_id)
    Path(profile_dir).mkdir(parents=True, exist_ok=True)
    return profile_dir


def profile_exists(workspace_path: str, account_id: str, platform: str = "youtube") -> bool:
    """Check if a browser profile directory has data (cookies etc)."""
    profile_dir = get_profile_dir(workspace_path, account_id, platform)
    # A used profile will have at least some files in it
    try:
        return any(os.scandir(profile_dir))
    except OSError:
        return False


async def launch_browser_for_login(
    workspace_path: str,
    account_id: str,
    platform: str = "youtube",
) -> None:
    """Launch a visible browser with the account's profile for manual login.

    The user logs in manually, then closes the browser. The profile is saved
    automatically by Playwright's persistent context.
    """
    from playwright.async_api import async_playwright

    profile_dir = get_profile_dir(workspace_path, account_id, platform)

    log.info("Launching browser for manual login (account=%s, profile=%s)",
             account_id, profile_dir)

    async with async_playwright() as p:
        context = await p.chromium.launch_persistent_context(
            user_data_dir=profile_dir,
            headless=False,
            viewport={"width": 1280, "height": 800},
            user_agent=CHROME_USER_AGENT,
            args=["--disable-blink-features=AutomationControlled"],
        )

        page = context.pages[0] if context.pages else await context.new_page()
        await page.goto("https://studio.youtube.com")

        log.info("Browser open — user should log in manually. Close browser when done.")

        # Wait for user to close all browser windows
        import asyncio
        while True:
            await asyncio.sleep(1)
            try:
                # If no pages remain, user closed the browser
                if len(context.pages) == 0:
                    break
            except Exception:
                break

        try:
            await context.close()
        except Exception:
            pass

    log.info("Login browser closed. Profile saved for account %s", account_id)
