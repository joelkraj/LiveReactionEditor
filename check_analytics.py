import sqlite3
conn = sqlite3.connect(r'C:\Users\Yeyian PC\Videos\ContentBot\lre.db')
conn.row_factory = sqlite3.Row

# Check cm_analytics table schema
print('=== cm_analytics schema ===')
rows = conn.execute('PRAGMA table_info(cm_analytics)').fetchall()
for r in rows:
    print(f'  {r["name"]}: {r["type"]}')

# Check if any data stored
print('\n=== cm_analytics data ===')
rows = conn.execute('SELECT COUNT(*) as cnt FROM cm_analytics').fetchone()
print(f'Total rows: {rows[0]}')

# Show recent entries
if rows[0] > 0:
    print('\n=== Recent entries ===')
    rows = conn.execute('SELECT * FROM cm_analytics ORDER BY scraped_at DESC LIMIT 5').fetchall()
    for r in rows:
        print('-' * 40)
        for k in r.keys():
            if r[k] is not None:
                print(f'  {k}: {r[k]}')
