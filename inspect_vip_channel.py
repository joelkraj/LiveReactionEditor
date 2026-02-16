import asyncio
import json
import logging
from core.content_manager.db import CMDatabase
from core.content_manager.scraper_adapter import ScraperAdapter

# Connect to DB (Use ACTUAL app path)
db_path = r"C:\Users\Yeyian PC\Videos\ContentBot\lre.db"

async def main():
    db = CMDatabase(db_path)
    scraper = ScraperAdapter()
    
    vip_channels = db.list_vip_channels()
    print(f"Scanning {len(vip_channels)} VIP channels for recent uploads...")
    
    with open("vip_scan_report.txt", "w", encoding="utf-8") as f:
        f.write(f"{'CHANNEL':<30} | {'DATE':<12} | {'TITLE'}\n")
        f.write("-" * 80 + "\n")

        for channel in vip_channels:
            try:
                # Fetch just top 2 to be fast
                videos = await asyncio.to_thread(scraper.fetch_channel_uploads, channel['channel_id'], max_results=2)
                if not videos:
                    f.write(f"{channel['channel_name']:<30} | {'NO VIDEOS':<12} | -\n")
                    print(f"Scanned {channel['channel_name']} (NO VIDEOS)")
                    continue
                    
                top_video = videos[0]
                # Enrich if date missing
                if not top_video.get("source_published_at"):
                    enriched = await scraper.enrich_candidates([top_video])
                    if enriched:
                        top_video = enriched[0]

                date = top_video.get('source_published_at', 'N/A')
                title = top_video.get('source_title', 'Unknown')[:40]
                f.write(f"{channel['channel_name'][:30]:<30} | {date:<12} | {title}\n")
                print(f"Scanned {channel['channel_name']} ({date})")
                
            except Exception as e:
                f.write(f"{channel['channel_name']:<30} | {'ERROR':<12} | {e}\n")
                print(f"Error scanning {channel['channel_name']}")

    print("Scan complete. See vip_scan_report.txt")

    # Test specific fix for SourBoys or problematic channel
    problem_channel = "UCUhhkjvDooP5oSWjBOj1Mbw" # SourBoys
    uploads_id = problem_channel.replace("UC", "UU", 1)
    playlist_url = f"https://www.youtube.com/playlist?list={uploads_id}"
    
    print(f"\n--- Testing UU Playlist for SourBoys ({uploads_id}) ---")
    
    import yt_dlp
    ydl_opts = {
        "extract_flat": True,
        "quiet": True,
        "playlistend": 5
    }
    
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        try:
            result = await asyncio.to_thread(ydl.extract_info, playlist_url, download=False)
            entries = result.get('entries', [])
            for i, e in enumerate(entries[:5]):
                print(f"{i} | {e.get('title')[:40]} | {e.get('upload_date')}")
        except Exception as e:
            print(f"Playlist test failed: {e}")

if __name__ == "__main__":
    asyncio.run(main())
