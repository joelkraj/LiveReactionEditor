"""
Debug upload URL extraction - runs through upload steps and captures what the page looks like.
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

from core.content_manager.db import CMDatabase

WORKSPACE = r"C:\Users\Yeyian PC\Videos\ContentBot"
DB_PATH = os.path.join(WORKSPACE, "lre.db")


async def debug_upload_url():
    from playwright.async_api import async_playwright
    from core.uploader.profiles import get_profile_dir

    db = CMDatabase(DB_PATH)
    accounts = db.get_all_accounts()
    account = next((a for a in accounts if a["name"] == "bodaActual"), None)

    if not account:
        print("Account not found")
        return

    account_id = account["id"]
    profile_path = get_profile_dir(WORKSPACE, account_id)

    print(f"Debugging URL extraction for: {account['name']}")
    print(f"Profile: {profile_path}")

    async with async_playwright() as p:
        browser = await p.chromium.launch_persistent_context(
            user_data_dir=str(profile_path),
            headless=False,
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

        # Go to Content page to see existing videos
        print("2. Going to Content page...")
        await page.goto("https://studio.youtube.com/channel/UC/videos/upload", wait_until="networkidle", timeout=30000)
        await asyncio.sleep(2)

        # Take screenshot
        screenshot_path = os.path.join(WORKSPACE, "debug_content_page.png")
        await page.screenshot(path=screenshot_path, full_page=True)
        print(f"3. Screenshot saved: {screenshot_path}")

        # Extract video links from the content page
        print("\n4. Looking for video links on content page...")
        video_links = await page.evaluate("""
            () => {
                const links = [];
                // Look for video links in the content table
                document.querySelectorAll('a[href*="/video/"]').forEach(a => {
                    const href = a.getAttribute('href');
                    const title = a.textContent || a.getAttribute('aria-label') || '';
                    links.push({ href, title: title.substring(0, 60) });
                });
                // Also try data-video-id attributes
                document.querySelectorAll('[data-video-id]').forEach(el => {
                    const vid = el.getAttribute('data-video-id');
                    if (vid) links.push({ videoId: vid, title: 'from data-video-id' });
                });
                return links;
            }
        """)

        print(f"\nFound {len(video_links)} video references:")
        for link in video_links[:10]:
            print(f"  {link}")

        # Also check page URL structure
        print(f"\n5. Current page URL: {page.url}")

        print("\nKeeping browser open for 10 seconds for manual inspection...")
        await asyncio.sleep(10)
        await browser.close()


if __name__ == "__main__":
    asyncio.run(debug_upload_url())
