import sqlite3
import uuid

conn = sqlite3.connect(r'C:\Users\Yeyian PC\Videos\ContentBot\lre.db')
cur = conn.cursor()

# Add xQc and Asmongold
channels = [
    ('UCmDTrq0LNgPodDOFZiSbsww', 'xQc', 'https://www.youtube.com/@xQc'),
    ('UCxS7yzZC9gKYcgL4pvN3rA', 'Asmongold TV', 'https://www.youtube.com/@AsmonTV'),
]

for channel_id, channel_name, channel_url in channels:
    cur.execute('''
        INSERT INTO cm_vip_source_channels (id, channel_id, channel_name, channel_url, discovered_via, hit_count, last_hit_at, created_at)
        VALUES (?, ?, ?, ?, 'manual', 0, datetime('now'), datetime('now'))
    ''', (str(uuid.uuid4()), channel_id, channel_name, channel_url))
    print(f'Added: {channel_name}')

conn.commit()
print(f'\nTotal VIPs now: {cur.execute("SELECT COUNT(*) FROM cm_vip_source_channels").fetchone()[0]}')
