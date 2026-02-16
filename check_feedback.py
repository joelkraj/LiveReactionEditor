import sqlite3
conn = sqlite3.connect(r'C:\Users\Yeyian PC\Videos\ContentBot\lre.db')
conn.row_factory = sqlite3.Row

print('=== Feedback records ===')
fb = conn.execute('SELECT * FROM cm_research_feedback').fetchall()
print(f'Total: {len(fb)}')
for f in fb:
    f = dict(f)
    source = f.get("source_channel", "N/A")
    outcome = f.get("outcome", "N/A")
    views = f.get("views", 0)
    print(f'  {source}: {outcome} ({views} views)')

print('\n=== Check candidates from VIP sources ===')
# Check if candidates have source_channel tracked
cand = conn.execute('''
    SELECT source_channel, COUNT(*) as cnt
    FROM cm_research_candidates
    WHERE source_channel IS NOT NULL AND source_channel != ''
    GROUP BY source_channel
    ORDER BY cnt DESC
    LIMIT 15
''').fetchall()
for c in cand:
    print(f'  {c[0]}: {c[1]} candidates')
