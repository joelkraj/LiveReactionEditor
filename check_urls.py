import sqlite3
conn = sqlite3.connect(r'C:\Users\Yeyian PC\Videos\ContentBot\lre.db')

# Check Ludwig candidate URLs
cand = conn.execute('SELECT source_url, source_channel FROM cm_research_candidates WHERE source_channel = "Ludwig" LIMIT 3').fetchall()
print('=== Ludwig candidate URLs ===')
for c in cand:
    print(f'  channel: {c[1]}')
    print(f'  url: {c[0]}')
    print()
