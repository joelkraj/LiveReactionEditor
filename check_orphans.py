import sqlite3
import os
from core.content_manager.db import CMDatabase

# Connect to DB
db_path = r"C:\Users\Yeyian PC\Videos\ContentBot\lre.db"
db = CMDatabase(db_path)

with db._connect() as conn:
    print("--- Research Runs ---")
    runs = conn.execute("SELECT id, mode, created_at FROM cm_research_runs ORDER BY created_at DESC LIMIT 10").fetchall()
    for run in runs:
        print(f"Run: {run['id']} | Mode: {run['mode']} | Created: {run['created_at']}")
    
    print("\n--- Orphan Banked Candidates (not in runs table) ---")
    orphans = conn.execute("""
        SELECT c.id, c.run_id, c.source_title 
        FROM cm_research_candidates c 
        LEFT JOIN cm_research_runs r ON c.run_id = r.id 
        WHERE r.id IS NULL AND c.status = 'banked'
    """).fetchall()
    for o in orphans:
        print(f"- {o['source_title'][:40]} | Run: {o['run_id']}")
