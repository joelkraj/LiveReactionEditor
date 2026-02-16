import sqlite3
import os
from core.content_manager.db import CMDatabase

# Connect to DB (Use ACTUAL app path)
db_path = r"C:\Users\Yeyian PC\Videos\ContentBot\lre.db"
print(f"Opening DB at {db_path}...")

db = CMDatabase(db_path)
with db._connect() as conn:
    # Count VIP channels
    vip_count = conn.execute("SELECT COUNT(*) FROM cm_vip_source_channels").fetchone()[0]
    print(f"VIP Channels: {vip_count}")
    
    # Count Banked
    banked_count = conn.execute("SELECT COUNT(*) FROM cm_research_candidates WHERE status = 'banked'").fetchone()[0]
    print(f"Banked Candidates: {banked_count}")
    
    # Count Briefed
    briefed_count = conn.execute("SELECT COUNT(*) FROM cm_research_candidates WHERE status = 'briefed'").fetchone()[0]
    print(f"Briefed Candidates: {briefed_count}")
    
    # Show last 5 banked
    print("\nLast 5 Banked Candidates:")
    rows = conn.execute("SELECT source_title, source_channel, source_published_at FROM cm_research_candidates WHERE status = 'banked' ORDER BY created_at DESC LIMIT 5").fetchall()
    for r in rows:
        print(f"- {r['source_title']} ({r['source_channel']}) [{r['source_published_at']}]")
