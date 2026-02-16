"""Test deep search - output to file to avoid buffering."""
import asyncio
import os
import sys
import logging

# Configure logging to file
logging.basicConfig(
    filename='test_output.log',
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
    log.info("Starting test...")
    db = CMDatabase()
    scraper = ScraperAdapter(cookies_from_browser="firefox")
    agent = ResearchAgent(db, scraper=scraper)
    
    log.info("Running run_longform...")
    result = await agent.run_longform(
        queries=['streamer drama', 'viral moment'],
        quota=10,
    )
    
    log.info("Result: %s", result)
    
    # Write result to file
    with open('test_result.txt', 'w', encoding='utf-8') as f:
        for k, v in result.items():
            f.write(f'{k}: {v}\n')
        
        promoted = result.get('vibe_promoted', 0)
        checked = result.get('vibe_checked', 0)
        enriched = result.get('enriched', 0)
        banked = result.get('banked', 0)
        
        f.write(f'\nFunnel: {banked} banked -> {enriched} enriched -> {checked} vibe checked -> {promoted} promoted\n')
        
        if promoted > 0:
            f.write('\n*** SUCCESS ***\n')
        else:
            f.write('\n*** 0 promoted ***\n')
    
    log.info("Done! Results in test_result.txt")

if __name__ == '__main__':
    asyncio.run(test())
