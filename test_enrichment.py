"""Test: how many candidates survive enrichment for a typical deep search query?"""
import sys, os, asyncio
from dotenv import load_dotenv
load_dotenv()
sys.path.insert(0, '.')
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

# Remove cookie setting since Chrome is locked and Edge isn't installed
os.environ.pop('YT_COOKIES_BROWSER', None)

from core.content_manager.scraper_adapter import ScraperAdapter

async def main():
    scraper = ScraperAdapter(max_results_per_query=50, enrich_workers=4, enrich_delay=1.0)
    
    # Phase 1: Search
    print("=== Phase 1: Search ===")
    results = await scraper.search_youtube("mrbeast controversy", max_results=50)
    print(f"Found: {len(results)}")
    
    has_views = sum(1 for r in results if r.get('source_views', 0) > 0)
    has_date = sum(1 for r in results if r.get('source_published_at'))
    has_duration = sum(1 for r in results if r.get('source_duration_seconds', 0) > 0)
    already_enriched = sum(1 for r in results if r.get('_enriched'))
    
    print(f"  Has views: {has_views}")
    print(f"  Has date: {has_date}")
    print(f"  Has duration: {has_duration}")
    print(f"  Already enriched: {already_enriched}")
    
    # Phase 2: Enrich
    print("\n=== Phase 2: Enrich ===")
    enriched = await scraper.enrich_candidates(results)
    
    enriched_count = sum(1 for r in enriched if r.get('_enriched'))
    has_views_after = sum(1 for r in enriched if r.get('source_views', 0) > 0)
    has_date_after = sum(1 for r in enriched if r.get('source_published_at'))
    
    print(f"Total: {len(enriched)}")
    print(f"  Enriched: {enriched_count}")
    print(f"  Has views: {has_views_after}")
    print(f"  Has date: {has_date_after}")
    
    # Show some that DIDN'T get enriched
    not_enriched = [r for r in enriched if not r.get('_enriched')]
    if not_enriched:
        print(f"\n=== Not enriched ({len(not_enriched)}) - sample ===")
        for r in not_enriched[:5]:
            print(f"  {r.get('source_title', '?')[:60]}")
            print(f"    Views: {r.get('source_views', 0)}, Date: {r.get('source_published_at', 'N/A')}")
    
    # Show some that DID get enriched
    got_enriched = [r for r in enriched if r.get('_enriched')]
    if got_enriched:
        print(f"\n=== Enriched ({len(got_enriched)}) - sample ===")
        for r in got_enriched[:5]:
            print(f"  {r.get('source_title', '?')[:60]}")
            print(f"    Views: {r.get('source_views', 0):,}, Date: {r.get('source_published_at', 'N/A')}")

asyncio.run(main())
