"""Check enrichment success rate"""
import sqlite3
import sys
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

DB_PATH = r'C:\Users\Yeyian PC\videos\contentbot\lre.db'

conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row

# Check the most recent run
run = conn.execute('''
    SELECT id, candidates_found, candidates_approved, created_at
    FROM cm_research_runs
    ORDER BY created_at DESC
    LIMIT 1
''').fetchone()

print(f"=== LATEST RUN: {run['id']} ===")
print(f"Found: {run['candidates_found']}")
print(f"Approved: {run['candidates_approved']}")

# Check candidates from this run
candidates = conn.execute('''
    SELECT COUNT(*) as cnt FROM cm_research_candidates WHERE run_id = ?
''', (run['id'],)).fetchone()

print(f"Candidates in DB: {candidates['cnt']}")

# Check blacklist entries
blacklist = conn.execute('SELECT COUNT(*) as cnt FROM cm_research_blacklist').fetchone()
print(f"Blacklisted: {blacklist['cnt']}")

# Check blacklist entries from recent runs
print("\n=== RECENT BLACKLIST ENTRIES ===")
recent_blacklist = conn.execute('''
    SELECT source_url, source_channel, reason, created_at
    FROM cm_research_blacklist
    ORDER BY created_at DESC
    LIMIT 10
''').fetchall()

for b in recent_blacklist:
    print(f"{b['created_at']}: {b['source_channel']} - {b['reason'] or 'no reason'}")

conn.close()
