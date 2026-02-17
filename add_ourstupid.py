import sqlite3
import uuid

conn = sqlite3.connect(r'C:\Users\Yeyian PC\Videos\ContentBot\lre.db')
conn.execute('''
    INSERT INTO cm_vip_source_channels (id, channel_id, channel_name, channel_url, discovered_via, hit_count, last_hit_at, created_at)
    VALUES (?, ?, ?, ?, ?, 0, datetime('now'), datetime('now'))
''', (str(uuid.uuid4()), 'UCR4z8ccOWNoUThB4VAMNBTg', 'OUR STUPID REACTIONS', 'https://www.youtube.com/@ourstupidreactions', 'manual'))
conn.commit()
print('Added OUR STUPID REACTIONS')
