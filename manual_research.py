
import asyncio
import logging
import sys
import os
from dotenv import load_dotenv

# Load .env
load_dotenv()

from core.content_manager.db import CMDatabase
from core.content_manager.research_agent import ResearchAgent
from core.content_manager.apify_adapter import ApifyAdapter

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
log = logging.getLogger("manual_research")

async def run_manual_research(query: str, mode: str = "longform"):
    workspace_path = os.getcwd() # Used for ContentFilter
    
    db = CMDatabase()
    log.info(f"Using database: {db.db_path}")
    
    apify = ApifyAdapter()
    agent = ResearchAgent(db, apify=apify, workspace_path=workspace_path)
    
    log.info(f"Starting {mode} research for: {query}")
    
    if mode == "shorts":
        results = await agent.run_shorts([query], quota=5)
    else:
        results = await agent.run_longform([query], quota=5)
    
    print("\n--- Research Results ---")
    print(f"Run ID: {results.get('run_id')}")
    print(f"Raw Scraped: {results.get('raw_scraped')}")
    print(f"Stored in Bank: {results.get('stored')}")
    print("------------------------\n")
    
    if results.get('stored', 0) > 0:
        print(f"Success! Check the Candidate Bank in your UI or run: sqlite3 \"{db.db_path}\" \"SELECT source_title FROM cm_research_candidates ORDER BY created_at DESC LIMIT 5;\"")
    else:
        print("No candidates passed the filter for this query.")

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python manual_research.py <query> [mode: longform/shorts]")
        sys.exit(1)
        
    query = sys.argv[1]
    mode = sys.argv[2] if len(sys.argv) > 2 else "longform"
    
    if mode not in ["longform", "shorts"]:
        print("Error: mode must be 'longform' or 'shorts'")
        sys.exit(1)
        
    asyncio.run(run_manual_research(query, mode))
