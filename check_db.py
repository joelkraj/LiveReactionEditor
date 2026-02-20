
from core.shorts_factory.session_db import SFDatabase
import os

db_path = os.path.join(os.getcwd(), "lre.db")
db = SFDatabase(db_path)

video_path = r"C:\Users\Yeyian PC\Videos\ContentBot\shorts_factory\inbox\10000.mp4"

print(f"Checking DB: {db_path}")
print(f"Checking file: {video_path}")

processed = db.is_file_processed(video_path)
print(f"Is file processed? {processed}")

# Also check for any jobs related to this file (matched by partial name)
jobs = db.get_all_batch_jobs()
print(f"Found {len(jobs)} batch jobs:")
for job in jobs:
    if "10000" in job["input_file"]:
        print(f"  - Job {job['id']}: status={job['status']}, file={job['input_file']}")
