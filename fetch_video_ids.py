"""
Fetch all video IDs from bodaActual channel and link to DB content.
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

from core.content_manager.db import CMDatabase

WORKSPACE = r"C:\Users\Yeyian PC\Videos\ContentBot"
DB_PATH = os.path.join(WORKSPACE, "lre.db")


async def fetch_all_videos():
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

    print(f"Fetching all videos for: {account['name']}")

    async with async_playwright() as p:
        browser = await p.chromium.launch_persistent_context(
            user_data_dir=str(profile_path),
            headless=False,
            args=["--disable-blink-features=AutomationControlled"],
        )

        page = browser.pages[0] if browser.pages else await browser.new_page()

        # Go to content page
        await page.goto("https://studio.youtube.com/channel/UC/videos/upload", wait_until="networkidle", timeout=30000)
        await asyncio.sleep(3)

        # Clear filters to show all videos
        try:
            clear_btn = await page.wait_for_selector('button[aria-label*="Clear"], button:has-text("Clear")', timeout=3000)
            if clear_btn:
                await clear_btn.click()
                await asyncio.sleep(1)
        except:
            pass

        # Extract all video IDs
        videos = await page.evaluate("""
            () => {
                const videos = [];
                const seen = new Set();

                // Method 1: Links with /video/ID/
                document.querySelectorAll('a[href*="/video/"]').forEach(a => {
                    const href = a.getAttribute('href');
                    const match = href.match(/\\/video\\/([a-zA-Z0-9_-]+)/);
                    if (match && !seen.has(match[1])) {
                        seen.add(match[1]);
                        videos.push({ id: match[1], href: href });
                    }
                });

                // Method 2: data-video-id
                document.querySelectorAll('[data-video-id]').forEach(el => {
                    const vid = el.getAttribute('data-video-id');
                    if (vid && !seen.has(vid)) {
                        seen.add(vid);
                        videos.push({ id: vid });
                    }
                });

                // Method 3: Look for video titles and associated links
                document.querySelectorAll('[role="row"], ytcp-video-row, tr').forEach(row => {
                    const link = row.querySelector('a[href*="/video/"]');
                    if (link) {
                        const match = link.getAttribute('href').match(/\\/video\\/([a-zA-Z0-9_-]+)/);
                        if (match && !seen.has(match[1])) {
                            const titleEl = row.querySelector('[title], [aria-label]');
                            const title = titleEl ? (titleEl.getAttribute('title') || titleEl.getAttribute('aria-label') || titleEl.textContent) : '';
                            seen.add(match[1]);
                            videos.push({ id: match[1], title: title.trim().substring(0, 100) });
                        }
                    }
                });

                return videos;
            }
        """)

        print(f"\nFound {len(videos)} unique videos:")
        for v in videos:
            print(f"  {v['id']}: {v.get('title', 'no title')}")

        # Get video titles via API for each ID
        print("\nFetching titles from YouTube API...")
        from core.content_manager.youtube_api import YouTubeAPIClient
        from dotenv import load_dotenv
        load_dotenv()
        api = YouTubeAPIClient()

        detailed_videos = []
        for v in videos:
            vid = v['id']
            try:
                details = api.get_video_details(vid)
                if details:
                    detailed_videos.append({
                        'id': vid,
                        'title': details.get('title', ''),
                        'duration': details.get('duration_seconds', 0),
                    })
                    print(f"  {vid}: {details.get('title', 'no title')[:50]}")
            except Exception as e:
                print(f"  {vid}: API error - {e}")
                detailed_videos.append({
                    'id': vid,
                    'title': v.get('title', ''),
                    'duration': 0,
                })

        await browser.close()
        return detailed_videos, account_id


if __name__ == "__main__":
    videos, account_id = asyncio.run(fetch_all_videos())

    if videos:
        print(f"\n\n=== Linking {len(videos)} videos to DB ===")

        db = CMDatabase(DB_PATH)

        # Get existing content
        all_content = db.get_all_content()
        print(f"Found {len(all_content)} content items in DB")

        linked = 0
        for video in videos:
            yt_id = video['id']
            title = video['title']
            duration = video.get('duration', 0)

            # Try to find matching content by title similarity
            best_match = None
            best_score = 0

            for c in all_content:
                c_title = c.get('file_name', '') or ''
                # Simple similarity: check if key words match
                score = 0
                title_lower = title.lower()
                c_lower = c_title.lower()

                # Check for common words
                for word in title_lower.split():
                    if len(word) > 3 and word in c_lower:
                        score += 1

                if score > best_score:
                    best_score = score
                    best_match = c

            if best_match and best_score >= 2:
                # Update the content with youtube_video_id
                db.update_content(best_match['id'], youtube_video_id=yt_id)
                print(f"  Linked: {best_match['file_name'][:40]} -> {yt_id}")
                linked += 1
            else:
                # Create new content entry for this video
                content_id = db.add_content(
                    file_path=f"youtube:{yt_id}",
                    file_name=f"{title}.mp4",
                    content_type="short" if duration < 60 else "longform",
                    source="youtube_existing",
                    duration_seconds=duration,
                    file_size_bytes=0,
                )
                if content_id:
                    db.update_content(content_id, youtube_video_id=yt_id, status="uploaded", account_id=account_id)
                    print(f"  Created: {title[:40]} -> {yt_id}")
                    linked += 1
                else:
                    print(f"  Skipped (no match): {title[:40]}")

        print(f"\nLinked {linked} videos")
