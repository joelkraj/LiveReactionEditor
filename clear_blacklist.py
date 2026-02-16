import sqlite3
import os
from core.content_manager.db import CMDatabase

# Connect to DB (Use ACTUAL app path from logs)
db_path = r"C:\Users\Yeyian PC\Videos\ContentBot\lre.db"
print(f"Opening DB at {db_path}...")

db = CMDatabase(db_path)
with db._connect() as conn:
    # Get count before
    count = conn.execute("SELECT COUNT(*) FROM cm_research_blacklist").fetchone()[0]
    print(f"Current blacklist size: {count} items")
    
    # Wipe
    conn.execute("DELETE FROM cm_research_blacklist")
    print("Blacklist cleared.")
    
    # Verify
    count_after = conn.execute("SELECT COUNT(*) FROM cm_research_blacklist").fetchone()[0]
    print(f"New blacklist size: {count_after}")
