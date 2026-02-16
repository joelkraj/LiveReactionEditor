
import sqlite3
import os

db_path = r'C:\Users\Yeyian PC\Videos\ContentBot\lre.db'

if not os.path.exists(db_path):
    print(f"Error: Database not found at {db_path}")
    exit(1)

conn = sqlite3.connect(db_path)
tables = [
    'cm_research_candidates', 
    'cm_research_runs', 
    'cm_research_feedback', 
    'cm_content', 
    'cm_clips', 
    'cm_tasks'
]

print(f"Clearing database at {db_path}...")

for t in tables:
    try:
        cursor = conn.execute(f"SELECT count(*) FROM {t}")
        count = cursor.fetchone()[0]
        conn.execute(f"DELETE FROM {t}")
        print(f"  - Cleared {t} ({count} rows deleted)")
    except sqlite3.OperationalError as e:
        print(f"  - Table {t} skipped (might not exist)")

conn.commit()
conn.close()
print("Database wipe complete.")
