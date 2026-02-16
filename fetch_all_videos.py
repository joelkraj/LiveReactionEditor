"""
Fetch ALL video IDs from bodaActual channel using YouTube Studio (includes Shorts).
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

from dotenv import load_dotenv
load_dotenv()

from core.content_manager.db import CMDatabase

WORKSPACE = r"C:\Users\Yeyian PC\Videos\ContentBot"
DB_PATH = os.path.join(WORKSPACE, "lre.db")


async def fetch_all():
    from playwright.async_api import async_playwright
    from core.uploader.profiles import get_profile_dir

    db = CMDatabase(DB_PATH)
    accounts = db.get_all_accounts()
    account = next((a for a in accounts if a["name"] == "bodaActual"), None)
    account_id = account["id"]
    profile_path = get_profile_dir(WORKSPACE, account_id)

    async with async_playwright() as p:
        browser = await p.chromium.launch_persistent_context(
            user_data_dir=str(profile_path),
            headless=False,
            args=["--disable-blink-features=AutomationControlled"],
        )
        page = browser.pages[0] if browser.pages else await browser.new_page()

        all_videos = {}

        # Check ALL tabs: uploads, shorts, live
        tabs = [
            ("uploads", "https://studio.youtube.com/channel/UC2259I5c8JTkzLCN3FRWuNQ/videos/upload"),
            ("shorts", "https://studio.youtube.com/channel/UC2259I5c8JTkzLCN3FRWuNQ/videos/short"),
        ]

        for tab_name, url in tabs:
            print(f"\n--- Checking {tab_name} tab ---")
            await page.goto(url, wait_until="networkidle", timeout=30000)
            await asyncio.sleep(3)

            videos = await page.evaluate("""
                () => {
                    const videos = [];
                    const seen = new Set();
                    document.querySelectorAll('a[href*="/video/"]').forEach(a => {
                        const href = a.getAttribute('href');
                        const match = href.match(/\\/video\\/([a-zA-Z0-9_-]{11})/);
                        if (match && !seen.has(match[1])) {
                            seen.add(match[1]);
                            // Try to get title from nearby elements
                            const row = a.closest('[class*="row"], tr, [role="row"]');
                            let title = '';
                            if (row) {
                                const titleEl = row.querySelector('[id="video-title"], [class*="title"], [title]');
                                if (titleEl) title = (titleEl.getAttribute('title') || titleEl.textContent || '').trim();
                            }
                            if (!title) {
                                title = a.textContent.trim().substring(0, 80);
                            }
                            videos.push({ id: match[1], title: title });
                        }
                    });
                    return videos;
                }
            """)

            print(f"Found {len(videos)} videos:")
            for v in videos:
                print(f"  {v['id']}: {v['title'][:50]}")
                all_videos[v['id']] = v

        await browser.close()

    # Now fetch metadata from YouTube API for all videos
    print(f"\n\n=== Fetching metadata for {len(all_videos)} videos via API ===")
    from core.content_manager.youtube_api import YouTubeAPIClient
    api = YouTubeAPIClient()

    video_ids = list(all_videos.keys())
    metadata = await api.get_video_metadata(video_ids)
    await api.close()

    for vid, data in metadata.items():
        all_videos[vid]['api_title'] = data.get('title', '')
        all_videos[vid]['duration'] = data.get('duration_seconds', 0)
        print(f"  {vid}: {data.get('title', 'N/A')[:50]} ({data.get('duration_seconds', 0)}s)")

    # Link to DB
    print(f"\n=== Linking videos to DB ===")
    all_content = db.get_all_content()
    linked = 0

    for vid, info in all_videos.items():
        title = info.get('api_title') or info.get('title', '')
        duration = info.get('duration', 0)
        content_type = "short" if duration and duration < 60 else "longform"

        # Check if already linked
        existing = None
        for c in all_content:
            if c.get('youtube_video_id') == vid:
                existing = c
                break

        if existing:
            print(f"  Already linked: {vid} -> {existing['id']}")
            continue

        # Try title match
        matched = None
        title_lower = title.lower()
        for c in all_content:
            c_name = (c.get('file_name', '') or '').lower().replace('.mp4', '')
            # Check if significant overlap
            if not c_name or not title_lower:
                continue
            if c_name[:25] in title_lower or title_lower[:25] in c_name:
                matched = c
                break

        if matched:
            db.update_content(matched['id'], youtube_video_id=vid, status="uploaded", account_id=account_id)
            print(f"  Linked existing: {matched['file_name'][:35]} -> {vid}")
            linked += 1
        else:
            content_id = db.add_content(
                file_path=f"youtube:{vid}",
                file_name=f"{title[:80]}.mp4" if title else f"{vid}.mp4",
                content_type=content_type,
                source="youtube_existing",
                duration_seconds=duration,
                file_size_bytes=0,
            )
            if content_id:
                db.update_content(content_id, youtube_video_id=vid, status="uploaded", account_id=account_id)
                print(f"  Created new: {title[:35]} -> {vid}")
                linked += 1

    # Also fix the uploaded_no_url content
    print(f"\n=== Fixing uploaded_no_url entries ===")
    bad_content = [c for c in db.get_all_content() if c.get('youtube_video_id') == 'uploaded_no_url']
    for c in bad_content:
        c_name = (c.get('file_name', '') or '').lower().replace('.mp4', '')
        for vid, info in all_videos.items():
            api_title = (info.get('api_title', '') or '').lower()
            if c_name[:20] in api_title or api_title[:20] in c_name:
                db.update_content(c['id'], youtube_video_id=vid)
                print(f"  Fixed: {c['file_name'][:35]} -> {vid}")
                break
        else:
            print(f"  No match for: {c['file_name'][:35]} (still uploaded_no_url)")

    print(f"\nDone! Linked {linked} new videos")


if __name__ == "__main__":
    asyncio.run(fetch_all())
