"""Full pipeline test with YouTube API enrichment + fixed vibe check."""
import asyncio, sys, json, logging

sys.stdout.reconfigure(encoding='utf-8')

logging.basicConfig(
    filename='test_full_pipeline.log',
    level=logging.INFO,
    format='%(asctime)s %(levelname)s %(name)s: %(message)s',
    force=True,
)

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
    
    result = await agent.run_longform(
        queries=['streamer drama', 'viral moment'],
        quota=10,
    )
    
    # Write results
    with open('test_full_pipeline_result.txt', 'w', encoding='utf-8') as f:
        for k, v in result.items():
            if k != 'queries':
                f.write(f'{k}: {v}\n')
        
        promoted = result.get('vibe_promoted', 0)
        checked = result.get('vibe_checked', 0)
        enriched = result.get('enriched', 0)
        banked = result.get('banked', 0)
        
        f.write(f'\nFunnel: {banked} banked -> {enriched} enriched -> {checked} vibe checked -> {promoted} promoted\n')
        
        if promoted > 0:
            f.write(f'\n*** SUCCESS - {promoted} candidates promoted! ***\n')
        else:
            f.write('\n*** 0 promoted ***\n')

asyncio.run(test())
