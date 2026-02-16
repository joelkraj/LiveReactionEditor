import sqlite3
import os
from core.content_manager.db import CMDatabase

# Connect to DB
db_path = r"C:\Users\Yeyian PC\Videos\ContentBot\lre.db"
print(f"Opening DB at {db_path}...")

db = CMDatabase(db_path)
with db._connect() as conn:
    rows = conn.execute("SELECT id, run_id, source_title, source_views, status FROM cm_research_candidates WHERE status = 'banked'").fetchall()
    
print(f"Total Banked Candidates: {len(rows)}")
for r in rows:
    print(f"- {r['source_title'][:40]} | Views: {r['source_views']} | Run: {r['run_id']} | Status: {r['status']}")
