
import sqlite3
import os
from datetime import datetime, timezone

db_path = r'C:\Users\Yeyian PC\Videos\ContentBot\lre.db'

if not os.path.exists(db_path):
    print(f"Error: Database not found at {db_path}")
    exit(1)

conn = sqlite3.connect(db_path)
conn.row_factory = sqlite3.Row

print("--- RESEARCH RUNS ---")
runs = conn.execute('SELECT id, status, query_terms, created_at FROM cm_research_runs ORDER BY created_at DESC LIMIT 5').fetchall()
for r in runs:
    print(dict(r))

print("\n--- CANDIDATE COUNTS BY STATUS ---")
stats = conn.execute('SELECT status, count(*) as cnt FROM cm_research_candidates GROUP BY status').fetchall()
for s in stats:
    print(dict(s))

print("\n--- BRIEFED CANDIDATES ---")
briefed = conn.execute('SELECT source_title, source_views, source_published_at, goldilocks_score, reaction_potential FROM cm_research_candidates WHERE status = "briefed"').fetchall()
for b in briefed:
    d = dict(b)
    # Check if they meet UI filters
    age_days = -1
    if d['source_published_at']:
        try:
            pub = datetime.fromisoformat(d['source_published_at'].replace("Z", "+00:00"))
            age_days = (datetime.now(timezone.utc) - pub).total_seconds() / 86400
        except:
            pass
    
    visible = (d['source_views'] >= 10000) and (0 <= age_days <= 30)
    print(f"{d['source_title'][:50]}... | Views: {d['source_views']} | Date: {d['source_published_at']} | Age: {age_days:.1f}d | Visible: {visible}")

conn.close()
