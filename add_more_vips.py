import sqlite3
import uuid

conn = sqlite3.connect(r'C:\Users\Yeyian PC\Videos\ContentBot\lre.db')
cur = conn.cursor()

# More reactors to add
channels = [
    ('UC_hSjGOO67A6gIDUcyuv_8A', 'Caylus (Infinite Lists)', 'https://www.youtube.com/@caylus'),
    ('UCwM8W2IEsCLRQWc6krOlRVw', 'James Marriott', 'https://www.youtube.com/@jamesmarriott'),
]

for channel_id, channel_name, channel_url in channels:
    cur.execute('''
        INSERT INTO cm_vip_source_channels (id, channel_id, channel_name, channel_url, discovered_via, hit_count, last_hit_at, created_at)
        VALUES (?, ?, ?, ?, 'manual', 0, datetime('now'), datetime('now'))
    ''', (str(uuid.uuid4()), channel_id, channel_name, channel_url))
    print(f'Added: {channel_name}')

conn.commit()
print(f'Total VIPs: {cur.execute("SELECT COUNT(*) FROM cm_vip_source_channels").fetchone()[0]}')
