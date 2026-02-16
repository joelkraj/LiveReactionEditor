"""Phase A verification: Clean end-to-end test with diverse queries.
Tests: YouTube API enrichment, recency filter (48h), vibe check, multi-pillar."""
import asyncio, sys, logging, time

sys.stdout.reconfigure(encoding='utf-8')

logging.basicConfig(
    filename='test_phase_a_final.log',
    level=logging.INFO,
    format='%(asctime)s %(levelname)s %(name)s: %(message)s',
    force=True,
)
# Also log to console for monitoring
console = logging.StreamHandler(sys.stdout)
console.setLevel(logging.INFO)
console.setFormatter(logging.Formatter('%(asctime)s %(levelname)s: %(message)s'))
logging.getLogger().addHandler(console)

from dotenv import load_dotenv
load_dotenv()
from core.ai_client import reset_client
reset_client()
from core.content_manager.research_agent import ResearchAgent
from core.content_manager.db import CMDatabase
from core.content_manager.scraper_adapter import ScraperAdapter

async def test():
    db = CMDatabase()
    scraper = ScraperAdapter()
    agent = ResearchAgent(db, scraper=scraper)
    
    start = time.time()
    
    # Test with 3 diverse pillars, 2 queries each (small but representative)
    test_queries = {
        "drama": {
            "queries": ["streamer drama", "influencer exposed"],
            "max_age_hours": 72,
        },
        "politics": {
            "queries": ["political controversy", "senate hearing viral"],
            "max_age_hours": 48,
        },
        "viral": {
            "queries": ["viral moment", "public freakout"],
            "max_age_hours": 72,
        },
    }
    
    results = {}
    total_banked = 0
    total_vibe_checked = 0
    total_promoted = 0
    
    for pillar, cfg in test_queries.items():
        print(f"\n{'='*60}")
        print(f"  PILLAR: {pillar} (max_age={cfg['max_age_hours']}h)")
        print(f"{'='*60}")
        
        result = await agent.run_longform(
            queries=cfg["queries"],
            quota=10,
            pillar=pillar,
            max_age_hours=cfg["max_age_hours"],
        )
        
        results[pillar] = result
        banked = result.get('banked', 0)
        checked = result.get('vibe_checked', 0)
        promoted = result.get('vibe_promoted', 0)
        total_banked += banked
        total_vibe_checked += checked
        total_promoted += promoted
        
        print(f"\n  {pillar}: {banked} banked -> {checked} vibe checked -> {promoted} promoted")
    
    elapsed = time.time() - start
    
    # Write summary
    summary = f"""
{'='*60}
  PHASE A FINAL TEST RESULTS
{'='*60}

Time: {elapsed:.0f}s ({elapsed/60:.1f} min)

Per-Pillar:
"""
    for pillar, result in results.items():
        banked = result.get('banked', 0)
        enriched = result.get('enriched', 0)
        checked = result.get('vibe_checked', 0)
        promoted = result.get('vibe_promoted', 0)
        rejected_detail = result.get('phase3_rejections', {})
        summary += f"  {pillar}:\n"
        summary += f"    Banked: {banked} | Enriched: {enriched} | Vibe checked: {checked} | Promoted: {promoted}\n"
        if rejected_detail:
            summary += f"    Phase 3 rejections: {rejected_detail}\n"
    
    summary += f"""
Totals:
  Banked: {total_banked}
  Vibe Checked: {total_vibe_checked}
  Promoted (7+): {total_promoted}
  
Target: 20+ promoted candidates
Result: {'PASS' if total_promoted >= 20 else 'NEEDS WORK'} ({total_promoted} promoted)
"""
    
    print(summary)
    with open('test_phase_a_final_result.txt', 'w', encoding='utf-8') as f:
        f.write(summary)

asyncio.run(test())
