"""
Link existing YouTube videos to DB content.
Uses YouTube API to fetch video details and creates/links DB entries.
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
os.chdir(os.path.dirname(__file__))

from dotenv import load_dotenv
load_dotenv()

from core.content_manager.db import CMDatabase
from core.content_manager.youtube_api import YouTubeAPIClient

WORKSPACE = r"C:\Users\Yeyian PC\Videos\ContentBot"
DB_PATH = os.path.join(WORKSPACE, "lre.db")


async def link_videos():
    db = CMDatabase(DB_PATH)
    api = YouTubeAPIClient()

    # Get bodaActual account
    accounts = db.get_all_accounts()
    account = next((a for a in accounts if a["name"] == "bodaActual"), None)
    if not account:
        print("Account not found")
        return

    account_id = account["id"]

    # Known video IDs from the content page scrape
    # (we can also add more manually if needed)
    video_ids = [
        "KLZIzTnVxas",  # Trump & Melania Meme Coin
        "A4-CEp5jIuk",  # Gas Station Supplement
    ]

    print(f"Fetching details for {len(video_ids)} videos...")
    metadata = await api.get_video_metadata(video_ids)

    print(f"\n=== Video Details ===")
    for vid, data in metadata.items():
        print(f"{vid}: {data.get('title', 'no title')[:50]}")
        print(f"  Duration: {data.get('duration_seconds', 0)}s")
        print(f"  Channel: {data.get('channel_title', 'unknown')}")

    # Get existing content
    all_content = db.get_all_content()
    print(f"\n=== Linking to DB ({len(all_content)} existing content) ===")

    linked = 0
    for vid, data in metadata.items():
        title = data.get('title', '')
        duration = data.get('duration_seconds', 0)
        content_type = "short" if duration < 60 else "longform"

        # Try to find matching content by title
        best_match = None
        for c in all_content:
            c_title = (c.get('file_name', '') or '').lower()
            if title.lower()[:30] in c_title or c_title[:30] in title.lower():
                best_match = c
                break

        if best_match:
            db.update_content(best_match['id'], youtube_video_id=vid, status="uploaded", account_id=account_id)
            print(f"  Linked: {best_match['file_name'][:40]} -> {vid}")
            linked += 1
        else:
            # Create new entry
            content_id = db.add_content(
                file_path=f"youtube:{vid}",
                file_name=f"{title}.mp4",
                content_type=content_type,
                source="youtube_existing",
                duration_seconds=duration,
                file_size_bytes=0,
            )
            if content_id:
                db.update_content(content_id, youtube_video_id=vid, status="uploaded", account_id=account_id)
                print(f"  Created: {title[:40]} -> {vid}")
                linked += 1

    await api.close()

    print(f"\nLinked {linked} videos total")

    # Now run analytics scrape to pull in the metrics
    print("\n=== Running analytics scrape ===")


if __name__ == "__main__":
    asyncio.run(link_videos())
