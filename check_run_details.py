"""Check detailed run log"""
import sqlite3
from datetime import datetime, timezone

DB_PATH = r'C:\Users\Yeyian PC\videos\contentbot\lre.db'

conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row

# Get the latest run
run = conn.execute('''
    SELECT id, created_at, candidates_found, candidates_approved
    FROM cm_research_runs
    ORDER BY created_at DESC
    LIMIT 1
''').fetchone()

print(f"=== LATEST RUN: {run['id']} ===")
print(f"Found: {run['candidates_found']}")
print(f"Approved: {run['candidates_approved']}")
print(f"Created: {run['created_at']}")

# Check candidates
candidates = conn.execute('''
    SELECT COUNT(*) as cnt, status
    FROM cm_research_candidates
    WHERE run_id = ?
    GROUP BY status
''', (run['id'],)).fetchall()

print(f"\n--- Candidates by status ---")
for c in candidates:
    print(f"  {c['status'] or 'unknown'}: {c['cnt']}")

# Check what's rejected
rejected = conn.execute('''
    SELECT COUNT(*) as cnt FROM cm_research_blacklist WHERE reason = 'rejected'
''').fetchone()
print(f"\nTotal blacklisted: {rejected['cnt']}")

conn.close()
