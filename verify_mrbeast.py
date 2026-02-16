import sqlite3
conn = sqlite3.connect(r'C:\Users\Yeyian PC\Videos\ContentBot\lre.db')

# Check ALL mrbeast
mb = conn.execute('SELECT source_url FROM cm_research_blacklist WHERE source_url LIKE "%mrbeast%"').fetchall()
print(f'MrBeast entries: {len(mb)}')
for m in mb:
    print(f'  {m[0]}')
