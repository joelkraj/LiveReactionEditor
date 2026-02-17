import sqlite3
import uuid

conn = sqlite3.connect(r'C:\Users\Yeyian PC\Videos\ContentBot\lre.db')
cur = conn.cursor()

# New VIP reactor channels to add
new_channels = [
    # Drama/News reactors
    ('UCKUCm3FepRrl-VKhq0Wwajg', 'No Life Shaq', 'https://www.youtube.com/@nolifeshaq', 'manual'),  # Music + drama reactions
    ('UCSUf5_EPEfl4zlBKZHkZdmw', 'Danny Gonzalez', 'https://www.youtube.com/@Danny-Gonzalez', 'manual'),  # Commentary + drama
    ('UCe56RtxwepRSyZ-b--SedOw', 'DangMattSmith', 'https://www.youtube.com/@dangmattsmith', 'manual'),  # General reactions
    
    # Trailer/Movie reactors
    ('UCvDWE_-HlBsiIMP6Lr07CYQ', 'CineDesi (Jaby Koay)', 'https://www.youtube.com/@CineDesi', 'manual'),  # Trailer reactions
]

print('Adding new VIP reactor channels...')
for channel_id, channel_name, channel_url, discovered_via in new_channels:
    cur.execute('''
        INSERT INTO cm_vip_source_channels (id, channel_id, channel_name, channel_url, discovered_via, hit_count, last_hit_at, created_at)
        VALUES (?, ?, ?, ?, ?, 0, datetime('now'), datetime('now'))
    ''', (str(uuid.uuid4()), channel_id, channel_name, channel_url, discovered_via))
    print(f'  Added: {channel_name}')

conn.commit()
print(f'\nDone! Added {len(new_channels)} channels.')
