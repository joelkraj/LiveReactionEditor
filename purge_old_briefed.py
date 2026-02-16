import sqlite3
import os
from datetime import datetime, timedelta
from core.content_manager.db import CMDatabase

# Connect to DB (Use ACTUAL app path from logs)
db_path = r"C:\Users\Yeyian PC\Videos\ContentBot\lre.db"
print(f"Opening DB at {db_path}...")

db = CMDatabase(db_path)

# Calculate cutoff date (e.g., 7 days ago)
cutoff = (datetime.now() - timedelta(days=7)).isoformat()

with db._connect() as conn:
    # 1. Identify old BRIEFED candidates (which bypassed the new filter)
    # We use source_published_at validation
    print("Scanning for old briefed candidates...")
    
    rows = conn.execute(
        "SELECT id, source_title, source_published_at FROM cm_research_candidates WHERE status = 'briefed'"
    ).fetchall()
    
    to_delete = []
    for row in rows:
        pub = row["source_published_at"]
        # Basic check: if it's year 2012, 2023, etc.
        # or if older than cutoff
        if not pub:
            to_delete.append(row)
            continue
            
        # Parse logic mirrors ResearchAgent._is_too_old strict mode
        is_old = False
        try:
            clean = pub.strip().replace("Z", "")
            if len(clean) == 8 and clean.isdigit():
                dt = datetime.strptime(clean, "%Y%m%d")
            else:
                 dt = datetime.fromisoformat(clean[:10])
            
            # If older than 7 days
            if dt < datetime.now() - timedelta(days=7):
                is_old = True
        except:
             is_old = True # Strict mode: if parse fails, it's old/bad
             
        if is_old:
            to_delete.append(row)

    print(f"Found {len(to_delete)} old/stale briefed candidates to purge.")
    
    if to_delete:
        ids = [r["id"] for r in to_delete]
        placeholders = ",".join(["?"] * len(ids))
        
        # Add to blacklist just in case
        for r in to_delete:
             # We need source_url for blacklist, fetch it
             url_row = conn.execute("SELECT source_url, source_channel FROM cm_research_candidates WHERE id = ?", (r["id"],)).fetchone()
             if url_row:
                 conn.execute(
                    "INSERT OR IGNORE INTO cm_research_blacklist (source_url, source_channel, reason, created_at) VALUES (?, ?, ?, ?)",
                    (url_row["source_url"], url_row["source_channel"], "purged_old_briefed", datetime.now().isoformat())
                 )

        # Hard Delete
        conn.execute(f"DELETE FROM cm_research_candidates WHERE id IN ({placeholders})", ids)
        conn.execute(f"DELETE FROM cm_research_feedback WHERE candidate_id IN ({placeholders})", ids)
        print("Purged and blacklisted.")
