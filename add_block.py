import sqlite3
conn = sqlite3.connect(r'C:\Users\Yeyian PC\Videos\ContentBot\lre.db')

# Add MrBeast variations to blacklist
to_block = [
    'blacklist:mrbeast',
    'blacklist:mrbeast gaming',
    'blacklist:mrbeast 2',
    'blacklist:mrbeast and beast philanthropy',
    'blacklist:beast reacts',
    'blacklist:beast animations',
    'blacklist:joe bart games',
    'blacklist:joe bart vods',
    'blacklist:joe bart clips',
]

added = 0
for keyword in to_block:
    try:
        cur = conn.execute('INSERT OR IGNORE INTO cm_research_blacklist (source_url) VALUES (?)', (keyword,))
        if cur.rowcount > 0:
            print(f'Added: {keyword}')
            added += 1
    except Exception as e:
        print(f'Error adding {keyword}: {e}')

conn.commit()

# Verify
mb = conn.execute("SELECT COUNT(*) FROM cm_research_blacklist WHERE source_url LIKE '%mrbeast%' OR source_url LIKE '%bart%'").fetchone()
print(f'\nTotal Beast+Bart in blacklist: {mb[0]}')
print(f'Added {added} new entries')
