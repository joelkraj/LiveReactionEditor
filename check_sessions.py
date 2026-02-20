import sys
sys.path.insert(0, 'core')
from shorts_factory.session_db import SFDatabase

db = SFDatabase(r'C:\Users\Yeyian PC\Videos\ContentBot\lre.db')
sessions = db.get_all_sessions()

print(f'Found {len(sessions)} sessions:')
for s in sessions:
    sid = s['session_id']
    fname = s['file_name']
    status = s['status']
    clips = s.get('clip_count', 0)
    print(f'  {sid}: {fname} - {status} - {clips} clips')
