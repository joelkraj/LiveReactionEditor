import sqlite3
conn = sqlite3.connect(r'C:\Users\Yeyian PC\Videos\ContentBot\lre.db')

# Find tables with vip/source/feedback
tables = conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
print("Tables with vip/source/feedback:")
for t in tables:
    name = t[0]
    if 'vip' in name.lower() or 'source' in name.lower() or 'feedback' in name.lower():
        print(f"  {name}")

# Check what Ludwig candidates look like
print("\n=== Ludwig candidates sample ===")
cand = conn.execute('''
    SELECT id, source_channel, source_title, category, status
    FROM cm_research_candidates 
    WHERE source_channel = ?
    LIMIT 3
''', ('Ludwig',)).fetchall()
for c in cand:
    print(f"  {c}")

# Check what discovered_via is
print("\n=== Candidates with discovered_via ===")
dv = conn.execute('''
    SELECT discovered_via, COUNT(*) as cnt
    FROM cm_research_candidates 
    GROUP BY discovered_via
''').fetchall()
for d in dv:
    print(f"  {d[0]}: {d[1]}")
