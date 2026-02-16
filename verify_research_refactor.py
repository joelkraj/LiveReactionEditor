
import asyncio
import logging
import os
import sqlite3
from datetime import datetime

# Setup logging
logging.basicConfig(level=logging.INFO)
log = logging.getLogger("manual_verify")

# User's code workspace
CODE_WORKSPACE = r"c:\Users\Yeyian PC\Desktop\LiveReactionEditor\LiveReactionEditor-v3"
# User's data workspace (where lre.db lives)
DATA_WORKSPACE = r"C:\Users\Yeyian PC\Videos\ContentBot"
DB_PATH = os.path.join(DATA_WORKSPACE, "lre.db")

def verify_db_schema():
    log.info(f"Checking schema in {DB_PATH}...")
    if not os.path.exists(DB_PATH):
        log.error("DB file not found!")
        return

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # Check columns in cm_research_candidates
    cursor.execute("PRAGMA table_info(cm_research_candidates)")
    columns = {row[1] for row in cursor.fetchall()}
    
    required = {"category", "last_seen_at", "source_channel_url", "outlier_multiplier", "goldilocks_score"}
    missing = required - columns
    
    if missing:
        log.error(f"Missing columns: {missing}")
    else:
        log.info("Schema verification PASSED: All new columns present.")
    
    conn.close()

async def manual_run():
    # Set fake API token if not present to avoid error during init (mocking)
    if "APIFY_API_TOKEN" not in os.environ:
        os.environ["APIFY_API_TOKEN"] = "TEST_TOKEN"

    from core.content_manager.db import CMDatabase
    from core.content_manager.research_agent import ResearchAgent
    from core.content_manager.content_filter import ContentFilter
    
    print("\n--- Testing Component Import ---")
    db = CMDatabase(DB_PATH)
    agent = ResearchAgent(db, workspace_path=DATA_WORKSPACE)
    cf = ContentFilter(DATA_WORKSPACE)
    print("Components initialized successfully.")

    # Trigger migration by init, NOW check schema
    verify_db_schema()

    # Mock Apify response to test logic flow without calling API
    print("\n--- Testing Logic Flow (Mock Data) ---")
    
    # 1. Test ContentFilter logic
    raw_candidates = [
        {"source_views": 1000, "source_published_at": datetime.now().isoformat(), "channel_avg_views": 100}, # Outlier 10x
        {"source_views": 100, "source_published_at": datetime.now().isoformat(), "channel_avg_views": 1000}, # Underperformer
    ]
    
    filtered = cf.filter_candidates(
        raw_candidates,
        min_outlier=2.0,
        min_velocity=0
    )
    
    if len(filtered) == 1 and filtered[0]["outlier_multiplier"] == 10.0:
        print("ContentFilter Logic: PASSED")
    else:
        print(f"ContentFilter Logic: FAILED (Got {len(filtered)} items)")

    # 2. Test DB Upsert
    print("\n--- Testing DB Upsert ---")
    # Must create a run first for FK constraint
    run_id = db.create_research_run(mode="longform", query_terms=["test"])
    print(f"Created run: {run_id}")

    cid = db.upsert_research_candidate(
        run_id=run_id,
        source_url="https://youtube.com/watch?v=TEST",
        source_views=5000,
        category="Finance",
        outlier_multiplier=5.0
    )
    print(f"Inserted candidate: {cid}")
    
    # Retrieve and verify
    cand = db.get_research_candidate(cid)
    if cand and cand["category"] == "Finance" and cand["outlier_multiplier"] == 5.0:
        print("DB Upsert: PASSED")
    else:
        print("DB Upsert: FAILED")

if __name__ == "__main__":
    # verify_db_schema() # Moved inside asyncio.run
    asyncio.run(manual_run())
