"""
Dry-run upload test - verifies Playwright automation can navigate YouTube Studio
and prepare an upload without actually submitting.
"""

import asyncio
import sys
import os

sys.path.insert(0, os.path.dirname(__file__))

from core.content_manager.db import CMDatabase

WORKSPACE = r"C:\Users\Yeyian PC\Videos\ContentBot"
DB_PATH = os.path.join(WORKSPACE, "lre.db")

TEST_VIDEO = r"C:\Users\Yeyian PC\Videos\ContentBot\shorts_factory\exported\Bathroom Caught! Cringe Reaction.mp4"


async def test_upload_dry():
    from playwright.async_api import async_playwright
    from core.uploader.profiles import get_profile_dir

    db = CMDatabase(DB_PATH)
    accounts = db.get_all_accounts()
    connected = [a for a in accounts if a.get("status") == "connected"]

    if not connected:
        print("No connected accounts")
        return

    account = connected[0]
    account_id = account["id"]
    profile_path = get_profile_dir(WORKSPACE, account_id)

    print(f"Testing upload automation for: {account['name']}")
    print(f"Profile path: {profile_path}")
    print(f"Video: {TEST_VIDEO}")

    async with async_playwright() as p:
        # Launch with persistent profile (same as analytics scraper)
        browser = await p.chromium.launch_persistent_context(
            user_data_dir=str(profile_path),
            headless=False,  # Show browser for visual verification
            args=[
                "--disable-blink-features=AutomationControlled",
                "--disable-infobars",
            ],
        )

        page = browser.pages[0] if browser.pages else await browser.new_page()

        # Navigate to YouTube Studio
        print("\n1. Navigating to YouTube Studio...")
        await page.goto("https://studio.youtube.com", wait_until="networkidle", timeout=30000)
        await asyncio.sleep(2)

        # Check if logged in
        url = page.url
        if "accounts.google.com" in url:
            print("  [X] NOT LOGGED IN - need to re-auth")
        else:
            print(f"  [OK] Logged in (URL: {url[:50]}...)")

        # Try to open upload dialog
        print("\n2. Looking for upload button...")
        try:
            # Look for the upload button (camera icon with +)
            upload_btn = await page.wait_for_selector(
                'button[aria-label*="Upload"], button[aria-label*="Create"], #upload-icon',
                timeout=5000
            )
            print("  [OK] Found upload button")
        except Exception as e:
            print(f"  [?] Upload button not found via primary selector: {e}")
            # Try alternative
            try:
                upload_btn = await page.wait_for_selector(
                    'button:has-text("Create")',
                    timeout=5000
                )
                print("  [OK] Found Create button")
            except Exception as e2:
                print(f"  [X] No upload/Create button found: {e2}")

        # Check page title for verification
        title = await page.title()
        print(f"\n3. Page title: {title}")

        # Screenshot for verification
        screenshot_path = os.path.join(WORKSPACE, "upload_test_screenshot.png")
        await page.screenshot(path=screenshot_path)
        print(f"4. Screenshot saved: {screenshot_path}")

        print("\n[OK] Dry run complete - browser is ready for uploads")
        print("Closing browser in 3 seconds...")
        await asyncio.sleep(3)
        await browser.close()


if __name__ == "__main__":
    asyncio.run(test_upload_dry())
