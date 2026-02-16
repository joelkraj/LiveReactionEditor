import asyncio
import logging
from logging import getLogger
import os
from core.content_manager.db import CMDatabase
from core.content_manager.scraper_adapter import ScraperAdapter
from core.content_manager.research_agent import ResearchAgent

# Setup logging
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    force=True
)
getLogger("core.content_manager.db").setLevel(logging.INFO) # Quiet DB logs
getLogger("urllib3").setLevel(logging.WARNING)

# Connect to DB (Use ACTUAL app path)
db_path = r"C:\Users\Yeyian PC\Videos\ContentBot\lre.db"
print(f"Opening DB at {db_path}...")

async def main():
    db = CMDatabase(db_path)
    scraper = ScraperAdapter()
    agent = ResearchAgent(db, scraper=scraper)
    
    print("Running VIP Poll manually...")
    try:
        results = await agent.run_vip_poll()
        print("\n--- Results ---")
        print(f"Banked: {results.get('banked', 0)}")
    except Exception as e:
        print(f"ERROR: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(main())
