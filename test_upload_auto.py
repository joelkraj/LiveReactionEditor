"""
Automated upload test - runs upload without prompts.
"""

import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

from core.content_manager.db import CMDatabase

WORKSPACE = r"C:\Users\Yeyian PC\Videos\ContentBot"
DB_PATH = os.path.join(WORKSPACE, "lre.db")

# Use the shorts video
TEST_VIDEO = r"C:\Users\Yeyian PC\Videos\ContentBot\shorts_factory\exported\Bathroom Caught! Cringe Reaction.mp4"
ACCOUNT_NAME = "bodaActual"  # The one with existing videos
VISIBILITY = "private"


async def run_upload():
    from core.uploader.worker import UploadWorker

    db = CMDatabase(DB_PATH)

    # Get the account
    accounts = db.get_all_accounts()
    account = next((a for a in accounts if a["name"] == ACCOUNT_NAME), None)
    if not account:
        print(f"Account '{ACCOUNT_NAME}' not found")
        return

    account_id = account["id"]
    print(f"Using account: {account['name']} ({account_id})")

    # Check if video exists
    if not os.path.isfile(TEST_VIDEO):
        print(f"Video not found: {TEST_VIDEO}")
        return

    # Create metadata
    base_name = os.path.splitext(os.path.basename(TEST_VIDEO))[0]
    metadata = json.dumps({
        "title": base_name[:100],
        "description": f"Test reaction video - {base_name}",
        "visibility": VISIBILITY,
        "tags": ["reaction", "test"],
    })

    # Add content to DB
    content_id = db.add_content(
        file_path=os.path.abspath(TEST_VIDEO),
        file_name=os.path.basename(TEST_VIDEO),
        content_type="short",
        source="upload_test",
        duration_seconds=0,
        file_size_bytes=os.path.getsize(TEST_VIDEO),
    )

    if not content_id:
        # Content might already exist - find it
        all_content = db.get_all_content()
        for c in all_content:
            if os.path.basename(c["file_path"]) == os.path.basename(TEST_VIDEO):
                content_id = c["id"]
                print(f"Found existing content: {content_id}")
                break

    if not content_id:
        print("Could not create or find content entry")
        return

    print(f"Content ID: {content_id}")

    # Update content with account and metadata
    db.update_content(content_id, status="scheduled", metadata=metadata, account_id=account_id)

    # Create upload job
    job_id = db.create_upload_job(
        content_id=content_id,
        account_id=account_id,
    )
    print(f"Job ID: {job_id}")

    # Track events
    events = []

    def on_event(event):
        etype = event.get("type", "")
        events.append(event)

        if etype == "job_step":
            print(f"  > Step: {event.get('step')}")
        elif etype == "job_completed":
            print(f"\n  [SUCCESS] Upload complete!")
            print(f"  URL: {event.get('video_url')}")
        elif etype == "job_needs_action":
            print(f"\n  [NEEDS ACTION] {event.get('reason')}")
            print(f"  Screenshot: {event.get('screenshot')}")
        elif etype == "job_failed":
            print(f"\n  [FAILED] {event.get('error')}")
        elif etype == "job_retry":
            print(f"  [RETRY {event.get('retry')}] {event.get('error')}")

    # Run the upload worker
    print("\nStarting upload...\n")

    worker = UploadWorker(
        db=db,
        workspace_path=WORKSPACE,
        on_event=on_event,
    )

    # Get the job and process it
    job = db.get_upload_job(job_id)
    if not job:
        print("Job not found!")
        return

    try:
        await worker._process_job(job)
    except Exception as e:
        print(f"\n[ERROR] {e}")

    print("\n--- Upload test complete ---")


if __name__ == "__main__":
    asyncio.run(run_upload())
