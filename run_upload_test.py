"""Non-interactive upload test — no prompts."""
import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

from core.content_manager.db import CMDatabase
from core.uploader.worker import UploadWorker

WORKSPACE = r"C:\Users\Yeyian PC\Videos\ContentBot"
DB_PATH = os.path.join(WORKSPACE, "lre.db")

def run_upload(video_path, content_type, account_idx, visibility):
    db = CMDatabase(DB_PATH)
    accounts = db.get_all_accounts()
    connected = [a for a in accounts if a.get("status") == "connected"]
    account = connected[account_idx]

    base_name = os.path.splitext(os.path.basename(video_path))[0][:100]

    metadata = json.dumps({
        "title": base_name,
        "description": f"Reaction video - {base_name}",
        "visibility": visibility,
        "tags": ["reaction", "entertainment"],
    })

    content_id = db.add_content(
        file_path=os.path.abspath(video_path),
        file_name=os.path.basename(video_path),
        content_type=content_type,
        source="manual_test",
        duration_seconds=0,
        file_size_bytes=os.path.getsize(video_path),
    )
    if not content_id:
        all_content = db.get_all_content()
        for c in all_content:
            if os.path.basename(c["file_path"]) == os.path.basename(video_path):
                content_id = c["id"]
                break
        if not content_id:
            print("Could not find or create content entry")
            return

    db.update_content(content_id, status="scheduled", metadata=metadata, account_id=account["id"])
    job_id = db.create_upload_job(content_id=content_id, account_id=account["id"])

    print(f"Account:  {account['name']}")
    print(f"Video:    {os.path.basename(video_path)}")
    print(f"Type:     {content_type}")
    print(f"Vis:      {visibility}")
    print(f"Job ID:   {job_id}")
    print(f"Starting upload...\n")

    def on_event(event):
        etype = event.get("type", "")
        if etype == "job_step":
            print(f"  > Step: {event.get('step')}")
        elif etype == "job_completed":
            print(f"\n  [OK] Upload complete! URL: {event.get('video_url')}")
        elif etype == "job_needs_action":
            print(f"\n  [!] Needs intervention: {event.get('reason')}")
            print(f"    Screenshot: {event.get('screenshot')}")
        elif etype == "job_failed":
            print(f"\n  [FAIL] Upload failed: {event.get('error')}")
        elif etype == "job_retry":
            print(f"\n  [RETRY] attempt {event.get('retry')}: {event.get('error')}")
        else:
            print(f"  [{etype}] {event}")

    async def do_upload():
        worker = UploadWorker(db=db, workspace_path=WORKSPACE, on_event=on_event)
        job = db.get_upload_job(job_id)
        await worker._process_job(job)

    asyncio.run(do_upload())


if __name__ == "__main__":
    mode = sys.argv[1]  # "short" or "long"
    if mode == "short":
        run_upload(
            r"C:\Users\Yeyian PC\Videos\ContentBot\shorts_factory\exported\Bathroom Caught! Cringe Reaction.mp4",
            "short", 1, "public",
        )
    elif mode == "long":
        run_upload(
            r"C:\Users\Yeyian PC\Videos\ContentBot\longform\edited\Trump & Melania Meme Coin Crypto Scams Did They Rug Pull!.mp4",
            "longform", 1, "private",
        )
