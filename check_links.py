import sqlite3
conn = sqlite3.connect(r'C:\Users\Yeyian PC\Videos\ContentBot\lre.db')
conn.row_factory = sqlite3.Row

print('=== Content with youtube_video_id ===')
rows = conn.execute('SELECT id, file_name, youtube_video_id, status FROM cm_content WHERE youtube_video_id IS NOT NULL').fetchall()
for r in rows:
    name = r['file_name'][:40] if r['file_name'] else 'None'
    yt_id = r['youtube_video_id'] or 'None'
    print(f'{r["id"]}: {name} -> {yt_id}')

print('\n=== Analytics linked to content ===')
rows = conn.execute('''
    SELECT a.id, a.content_id, a.youtube_video_id, a.views, c.file_name
    FROM cm_analytics a
    LEFT JOIN cm_content c ON c.id = a.content_id
    ORDER BY a.views DESC
''').fetchall()
for r in rows:
    name = r['file_name'][:30] if r['file_name'] else 'None'
    print(f'{r["id"]}: {name} | yt={r["youtube_video_id"]} | views={r["views"]}')
