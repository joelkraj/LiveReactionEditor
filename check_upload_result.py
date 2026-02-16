import sqlite3
conn = sqlite3.connect(r'C:\Users\Yeyian PC\Videos\ContentBot\lre.db')
conn.row_factory = sqlite3.Row

# Check content for uploaded items
print('=== Content with upload activity ===')
for cid in ['e05c975a', 'a2728068']:
    row = conn.execute('SELECT id, file_name, status, youtube_video_id, account_id FROM cm_content WHERE id = ?', (cid,)).fetchone()
    if row:
        print(f'{row["id"]}: {row["file_name"]}')
        print(f'  status={row["status"]} yt_id={row["youtube_video_id"]} account={row["account_id"]}')
    else:
        print(f'{cid}: NOT FOUND')

# Check ALL content with youtube_video_id
print('\n=== All content with youtube_video_id ===')
rows = conn.execute('SELECT id, file_name, youtube_video_id FROM cm_content WHERE youtube_video_id IS NOT NULL').fetchall()
print(f'Found {len(rows)} items')
for r in rows:
    print(f'  {r["id"]}: {r["file_name"]} -> {r["youtube_video_id"]}')
