"""Test yt-dlp enrichment with browser cookies"""
import sys, os
from dotenv import load_dotenv
load_dotenv()

# Try edge since chrome DB is locked while browser is running
os.environ['YT_COOKIES_BROWSER'] = 'edge'

sys.path.insert(0, '.')
from core.content_manager.scraper_adapter import ScraperAdapter

scraper = ScraperAdapter()
print(f"Cookie browser: {scraper.cookies_from_browser}")

# Test enrichment on a known video
url = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"  # Rick Astley
print(f"\nEnriching: {url}")

result = scraper._fetch_full_metadata(url)
if result:
    views = result.get('source_views', 0)
    print(f"Title: {result.get('source_title', 'N/A')}")
    print(f"Views: {views:,}")
    print(f"Duration: {result.get('source_duration_seconds', 0)}s")
    print(f"Published: {result.get('source_published_at', 'N/A')}")
    print(f"Enriched: {result.get('_enriched', False)}")
else:
    print("FAILED - no result")
    print("\nTrying WITHOUT cookies...")
    os.environ.pop('YT_COOKIES_BROWSER', None)
    scraper2 = ScraperAdapter()
    result2 = scraper2._fetch_full_metadata(url)
    if result2:
        views = result2.get('source_views', 0)
        print(f"Title: {result2.get('source_title', 'N/A')}")
        print(f"Views: {views:,}")
        print(f"Enriched: {result2.get('_enriched', False)}")
    else:
        print("Also FAILED without cookies")
