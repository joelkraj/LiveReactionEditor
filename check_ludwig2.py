import sqlite3
conn = sqlite3.connect(r'C:\Users\Yeyian PC\Videos\ContentBot\lre.db')

print('=== Ludwig candidates (what videos are being flagged as candidates) ===')
lud = conn.execute('''
    SELECT id, source_title, status, goldilocks_score
    FROM cm_research_candidates 
    WHERE source_channel = "Ludwig"
    ORDER BY goldilocks_score DESC
    LIMIT 10
''').fetchall()
for l in lud:
    title = l[1]
    status = l[2]
    score = l[3]
    print(f'  [{score}] {title} - {status}')

print('\n=== Joe Bart candidates ===')
joe = conn.execute('''
    SELECT id, source_title, status, goldilocks_score
    FROM cm_research_candidates 
    WHERE source_channel LIKE "Joe Bart%"
    ORDER BY goldilocks_score DESC
    LIMIT 10
''').fetchall()
for j in joe:
    title = j[1]
    status = j[2]
    score = j[3]
    print(f'  [{score}] {title} - {status}')

print('\n=== What IS Joe Bart? ===')
# Check if Joe Bart is a known reactor
results = conn.execute('''
    SELECT source_channel, COUNT(*) as cnt
    FROM cm_research_candidates
    WHERE source_channel LIKE "%Joe%"
    GROUP BY source_channel
    ORDER BY cnt DESC
''').fetchall()
for r in results:
    print(f'  {r[0]}: {r[1]} candidates')
