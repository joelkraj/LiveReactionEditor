import sqlite3
conn = sqlite3.connect(r'C:\Users\Yeyian PC\Videos\ContentBot\lre.db')

# Check counts
bl_count = conn.execute('SELECT COUNT(*) FROM cm_research_blacklist').fetchone()
print(f'Total blacklist entries: {bl_count[0]}')

# Check mrbeast entries
mb = conn.execute("SELECT source_url FROM cm_research_blacklist WHERE source_url LIKE '%beast%' OR source_url LIKE '%bart%'").fetchall()
print(f'\nBeast + Bart entries: {len(mb)}')
for m in mb:
    print(f'  {m[0]}')
