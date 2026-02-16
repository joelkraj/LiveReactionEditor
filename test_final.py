"""Full pipeline test with all fixes - recency, vibe check, YouTube API."""
import asyncio
import os
import sys
import json
import logging
from datetime import datetime

sys.stdout.reconfigure(encoding='utf-8')
logging.basicConfig(
    filename='test_final.log',
    level=logging.INFO,
    format='%(asctime)s %(levelname)s %(name)s: %(message)s',
    force=True,
)
log = logging.getLogger('test')

from dotenv import load_dotenv
load_dotenv()

from core.ai_client import get_client, reset_client
reset_client()
from core.content_manager.research_agent import ResearchAgent, LONGFORM_DEFAULTS
from core.content_manager.db import CMDatabase
from core.content_manager.scraper_adapter import ScraperAdapter

async def test():
    log.info("=" * 50)
    log.info("FULL PIPELINE TEST - All fixes applied")
    log.info("=" * 50)
    log.info(f"Recency filter: {LONGFORM_DEFAULTS.get('max_age_hours')} hours")
    log.info(f"Vibe check max_tokens: 500")
    log.info(f"Enrichment: YouTube Data API v3")
    log.info("")
    
    db = CMDatabase()
    scraper = ScraperAdapter()
    agent = ResearchAgent(db, scraper=scraper)
    
    log.info("Running run_longform...")
    result = await agent.run_longform(
        queries=['streamer drama', 'viral moment'],
        quota=20,
    )
    
    log.info("=" * 50)
    log.info("RESULTS")
    log.info("=" * 50)
    for k, v in result.items():
        if k != 'queries':
            log.info(f"  {k}: {v}")
    
    promoted = result.get('vibe_promoted', 0)
    checked = result.get('vibe_checked', 0)
    enriched = result.get('enriched', 0)
    banked = result.get('banked', 0)
    
    log.info("")
    log.info(f"FUNNEL: {banked} banked -> {enriched} enriched -> {checked} vibe checked -> {promoted} promoted")
    
    if promoted >= 10:
        log.info("")
        log.info(f"*** SUCCESS - {promoted} candidates promoted! ***")
    elif promoted > 0:
        log.info("")
        log.info(f"*** PARTIAL SUCCESS - {promoted} candidates promoted ***")
    else:
        log.info("")
        log.info("*** 0 promoted - investigate further ***")
    
    # Write summary file
    with open('test_final_result.txt', 'w', encoding='utf-8') as f:
        f.write(f"Recency: {LONGFORM_DEFAULTS.get('max_age_hours')}h\n")
        f.write(f"Banked: {banked}\n")
        f.write(f"Enriched: {enriched}\n")
        f.write(f"Vibe checked: {checked}\n")
        f.write(f"Promoted: {promoted}\n")
        f.write(f"\nResult: {'SUCCESS' if promoted >= 10 else 'PARTIAL' if promoted > 0 else 'FAIL'}\n")
    
    log.info("Done! Summary in test_final_result.txt")

if __name__ == '__main__':
    asyncio.run(test())
