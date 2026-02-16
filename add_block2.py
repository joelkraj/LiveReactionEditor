import sqlite3
from datetime import datetime, timezone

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
        now = datetime.now(timezone.utc).isoformat()
        conn.execute(
            'INSERT OR IGNORE INTO cm_research_blacklist (source_url, reason, created_at) VALUES (?, ?, ?)',
            (keyword, 'auto-added: zero hit rate source', now)
        )
        added += 1
    except Exception as e:
        print(f'Error adding {keyword}: {e}')

conn.commit()

# Verify
mb = conn.execute("SELECT COUNT(*) FROM cm_research_blacklist WHERE source_url LIKE '%mrbeast%' OR source_url LIKE '%bart%'").fetchone()
print(f'Total Beast+Bart in blacklist: {mb[0]}')
print(f'Attempted to add {added} entries')
