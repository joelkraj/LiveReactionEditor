import sqlite3
conn = sqlite3.connect(r'C:\Users\Yeyian PC\Videos\ContentBot\lre.db')

# Fix empty filenames
conn.execute("UPDATE cm_content SET file_name = 'Trump & Melania Meme Coin Crypto Scams.mp4' WHERE youtube_video_id = 'KLZIzTnVxas'")
conn.execute("UPDATE cm_content SET file_name = 'How a $10 Gas Station Supplement Ruined His Life.mp4' WHERE youtube_video_id = 'A4-CEp5jIuk'")
conn.commit()
print('Fixed empty filenames')

# Verify
conn.row_factory = sqlite3.Row
rows = conn.execute('SELECT id, file_name, youtube_video_id FROM cm_content WHERE youtube_video_id IS NOT NULL').fetchall()
print('\n=== Updated content ===')
for r in rows:
    print(f'{r["id"]}: {r["file_name"][:40]} -> {r["youtube_video_id"]}')
