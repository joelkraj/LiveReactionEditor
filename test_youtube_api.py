"""Test YouTube API batch enrichment."""
import asyncio
import os
import sys
import logging

sys.stdout.reconfigure(encoding='utf-8')

logging.basicConfig(
    filename='test_youtube_api.log',
    level=logging.INFO,
    format='%(asctime)s %(levelname)s %(name)s: %(message)s',
    force=True,
)
log = logging.getLogger('test')

from dotenv import load_dotenv
load_dotenv()

from core.ai_client import get_client, reset_client
reset_client()
from core.content_manager.research_agent import ResearchAgent
from core.content_manager.db import CMDatabase
from core.content_manager.scraper_adapter import ScraperAdapter

async def test():
    log.info("Starting YouTube API enrichment test...")
    
    db = CMDatabase()
    scraper = ScraperAdapter()  # No cookies needed for YouTube API
    agent = ResearchAgent(db, scraper=scraper)
    
    log.info("Running run_longform with YouTube API enrichment...")
    
    result = await agent.run_longform(
        queries=['streamer drama', 'viral moment'],
        quota=10,
    )
    
    log.info("Result: %s", result)
    
    with open('test_youtube_api_result.txt', 'w', encoding='utf-8') as f:
        for k, v in result.items():
            if k != 'queries':
                f.write(f'{k}: {v}\n')
        
        promoted = result.get('vibe_promoted', 0)
        checked = result.get('vibe_checked', 0)
        enriched = result.get('enriched', 0)
        banked = result.get('banked', 0)
        
        f.write(f'\nFunnel: {banked} banked -> {enriched} enriched -> {checked} vibe checked -> {promoted} promoted\n')
        
        if promoted > 0:
            f.write('\n*** SUCCESS - Candidates promoted! ***\n')
        else:
            f.write('\n*** 0 promoted ***\n')
    
    log.info("Done! Results in test_youtube_api_result.txt")

if __name__ == '__main__':
    asyncio.run(test())
