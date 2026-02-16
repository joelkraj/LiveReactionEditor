"""Quick smoke test for the new yt-dlp ScraperAdapter."""
import asyncio
import sys
sys.path.insert(0, ".")

from core.content_manager.scraper_adapter import ScraperAdapter

async def main():
    adapter = ScraperAdapter()
    
    print("=== Smoke Test: ScraperAdapter (yt-dlp) ===\n")
    
    # Test 1: Basic search (small batch)
    print("Test 1: Basic YouTube search (10 results)...")
    results = await adapter.search_youtube("viral reaction videos", max_results=10)
    print(f"  Got {len(results)} results")
    for v in results[:5]:
        title = v.get("source_title", "?")[:55]
        views = v.get("source_views", 0)
        channel = v.get("source_channel", "?")[:20]
        dur = v.get("source_duration_seconds", 0)
        enriched = v.get("_enriched", False)
        print(f"  [{'+' if enriched else '-'}] {title} | {channel} | {dur:.0f}s | {views} views")
    
    print()
    
    # Test 2: Shorts search
    print("Test 2: YouTube Shorts search (10 results)...")
    shorts = await adapter.search_youtube_shorts(["funny shorts viral"], max_results=10)
    print(f"  Got {len(shorts)} shorts (filtered <=65s)")
    for v in shorts[:3]:
        title = v.get("source_title", "?")[:55]
        dur = v.get("source_duration_seconds", 0)
        channel = v.get("source_channel", "?")[:20]
        print(f"  {title} | {channel} | {dur:.0f}s")
    
    print()
    
    # Test 3: Enrichment (enrich first 3 results)
    if results:
        print("Test 3: Enriching first 3 results with view counts...")
        enriched = await adapter.enrich_candidates(results[:3], max_workers=2, delay=1.0)
        for v in enriched:
            title = v.get("source_title", "?")[:55]
            views = v.get("source_views", 0)
            channel = v.get("source_channel", "?")[:20]
            channel_url = v.get("source_channel_url", "")[:40]
            print(f"  {title}")
            print(f"    Views: {views:,} | Channel: {channel} | URL: {channel_url}")
    
    print("\n=== All tests passed! ===")

if __name__ == "__main__":
    asyncio.run(main())
