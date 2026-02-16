"""Test deep search end-to-end"""
import sys
import os
import asyncio
import sqlite3
from datetime import datetime

# Load env vars BEFORE any imports
from dotenv import load_dotenv
load_dotenv()

sys.path.insert(0, '.')

# Reset the AI client singleton to pick up the loaded env vars
from core.ai_client import reset_client
reset_client()

# Set the DB path
DB_PATH = r'C:\Users\Yeyian PC\videos\contentbot\lre.db'
os.environ['LRE_DB_PATH'] = DB_PATH

from core.content_manager.db import CMDatabase
from core.content_manager.research_agent import ResearchAgent
from core.content_manager.scraper_adapter import ScraperAdapter

def log(msg):
    timestamp = datetime.now().strftime("%H:%M:%S")
    print(f"[{timestamp}] {msg}")
    sys.stdout.flush()

async def test_deep_search():
    log("=" * 60)
    log("DEEP SEARCH END-TO-END TEST")
    log("=" * 60)

    # Verify env vars loaded
    or_key = os.environ.get('LRE_API__TOKEN', '')
    gemini_key = os.environ.get('GEMINI_API_KEY', '')
    log(f"LRE_API__TOKEN: {'SET' if or_key else 'NOT SET'} ({len(or_key)} chars)")
    log(f"GEMINI_API_KEY: {'SET' if gemini_key else 'NOT SET'} ({len(gemini_key)} chars)")

    db = CMDatabase(DB_PATH)
    scraper = ScraperAdapter()
    agent = ResearchAgent(db, scraper=scraper)

    # Check initial state
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    initial_count = conn.execute('SELECT COUNT(*) as cnt FROM cm_research_candidates').fetchone()['cnt']
    log(f"Initial candidate count: {initial_count}")

    # Run deep search with a simple query
    log("\n--- Starting deep search ---")
    queries = ['mrbeast controversy']

    try:
        result = await agent.run_longform(
            queries=queries,
            quota=20,
            max_age_hours=720,  # 30 days
        )

        log(f"\n--- Search complete ---")
        log(f"Run ID: {result.get('run_id')}")
        log(f"Banked: {result.get('banked', 0)}")
        log(f"Winners: {result.get('winners', 0)}")
        if result.get('error'):
            log(f"ERROR: {result.get('error')}")

        run_id = result.get('run_id')

        # Check what's in the DB now
        final_count = conn.execute('SELECT COUNT(*) as cnt FROM cm_research_candidates').fetchone()['cnt']
        log(f"\nFinal candidate count: {final_count}")
        log(f"New candidates: {final_count - initial_count}")

        # Check candidates from this run
        if run_id:
            run_candidates = conn.execute('''
                SELECT COUNT(*) as cnt FROM cm_research_candidates WHERE run_id = ?
            ''', (run_id,)).fetchone()['cnt']
            log(f"Candidates from this run: {run_candidates}")

            # Sample candidates
            samples = conn.execute('''
                SELECT id, source_title, source_duration_seconds, source_views, status, trigger_score
                FROM cm_research_candidates
                WHERE run_id = ?
                LIMIT 5
            ''', (run_id,)).fetchall()

            log(f"\n--- Sample candidates ---")
            for c in samples:
                title = (c['source_title'] or '?')[:50]
                log(f"  {c['id']}: dur={c['source_duration_seconds']}s views={c['source_views']} trigger={c['trigger_score']} | {title}...")

        # Check the run record
        run_record = conn.execute('''
            SELECT id, status, candidates_found, candidates_approved, error_message
            FROM cm_research_runs WHERE id = ?
        ''', (run_id,)).fetchone()

        if run_record:
            log(f"\n--- Run record ---")
            log(f"  Status: {run_record['status']}")
            log(f"  Found: {run_record['candidates_found']}")
            log(f"  Approved: {run_record['candidates_approved']}")
            if run_record['error_message']:
                log(f"  Error: {run_record['error_message'][:100]}")

        conn.close()
        return result

    except Exception as e:
        log(f"EXCEPTION: {e}")
        import traceback
        traceback.print_exc()
        conn.close()
        return {"error": str(e)}

if __name__ == "__main__":
    result = asyncio.run(test_deep_search())
    log("\nDone!")
