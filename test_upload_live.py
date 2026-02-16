"""
Live upload test — walks through account setup + test uploads.

Usage:
  python test_upload_live.py setup          # Add account + open browser for login
  python test_upload_live.py upload-long    # Upload the longform test video
  python test_upload_live.py upload-short   # Upload the shorts test video
  python test_upload_live.py status         # Check DB state
"""

import asyncio
import json
import os
import sys
import uuid
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(__file__))

from core.content_manager.db import CMDatabase

WORKSPACE = r"C:\Users\Yeyian PC\Videos\ContentBot"
DB_PATH = os.path.join(WORKSPACE, "lre.db")

LONGFORM_VIDEO = r"C:\Users\Yeyian PC\Videos\ContentBot\longform\edited\Trump & Melania Meme Coin Crypto Scams Did They Rug Pull!.mp4"
SHORTS_VIDEO = r"C:\Users\Yeyian PC\Videos\ContentBot\shorts_factory\exported\Bathroom Caught! Cringe Reaction.mp4"


def get_db():
    return CMDatabase(DB_PATH)


def cmd_status():
    db = get_db()
    accounts = db.get_all_accounts()
    print(f"\n=== Accounts ({len(accounts)}) ===")
    for a in accounts:
        print(f"  ID: {a['id']}")
        print(f"  Name: {a['name']}")
        print(f"  Status: {a['status']}")
        print(f"  Platform: {a['platform']}")
        print()

    # Check for content
    try:
        all_content = db.get_all_content()
        print(f"=== Content ({len(all_content)}) ===")
        for c in all_content:
            print(f"  {c['file_name']} | status={c['status']} | type={c['type']}")
    except Exception:
        print("No content in DB yet")

    # Check for upload jobs
    try:
        jobs = db.get_all_upload_jobs()
        print(f"\n=== Upload Jobs ({len(jobs)}) ===")
        for j in jobs:
            print(f"  {j['id'][:8]}... | status={j['status']} | step={j.get('current_step')}")
    except Exception:
        print("No upload jobs")


def cmd_setup():
    db = get_db()

    # Check if accounts already exist
    accounts = db.get_all_accounts()
    if accounts:
        print(f"Already have {len(accounts)} account(s):")
        for a in accounts:
            print(f"  {a['name']} (status: {a['status']})")
        ans = input("\nAdd another account? (y/n): ").strip().lower()
        if ans != "y":
            # Offer to re-login existing account
            print("\nTo re-login an existing account, run: python test_upload_live.py login <account_name>")
            return

    name = input("YouTube channel name: ").strip()
    if not name:
        print("No name provided — aborting")
        return

    account_id = db.create_account(name=name, platform="youtube")
    print(f"\nAccount created: {name} (ID: {account_id})")

    # Mark as connected
    db.update_account(account_id, status="connected")

    # Now open browser for manual login
    print(f"\nOpening browser for YouTube Studio login...")
    print("Log into the YouTube account, then CLOSE the browser window.")
    print("Your login session will be saved automatically.\n")

    asyncio.run(_login_browser(account_id))
    print(f"\n✓ Login session saved for '{name}'")


async def _login_browser(account_id):
    from core.uploader.profiles import launch_browser_for_login
    await launch_browser_for_login(WORKSPACE, account_id)


def cmd_login(account_name=None):
    db = get_db()
    accounts = db.get_all_accounts()

    if not accounts:
        print("No accounts. Run: python test_upload_live.py setup")
        return

    if account_name:
        account = next((a for a in accounts if a["name"].lower() == account_name.lower()), None)
    elif len(accounts) == 1:
        account = accounts[0]
    else:
        print("Multiple accounts — specify which one:")
        for a in accounts:
            print(f"  {a['name']}")
        return

    if not account:
        print(f"Account '{account_name}' not found")
        return

    print(f"Opening browser for: {account['name']}")
    print("Log in, then close the browser window.\n")
    asyncio.run(_login_browser(account["id"]))
    print(f"\n✓ Login session saved for '{account['name']}'")


def cmd_upload(video_path, content_type, visibility="private"):
    """Upload a video to the first connected account."""
    db = get_db()
    accounts = db.get_all_accounts()
    connected = [a for a in accounts if a.get("status") == "connected"]

    if not connected:
        print("No connected accounts. Run: python test_upload_live.py setup")
        return

    if len(connected) == 1:
        account = connected[0]
    else:
        print("Multiple connected accounts:")
        for i, a in enumerate(connected):
            print(f"  [{i}] {a['name']}")
        choice = input("Pick account number: ").strip()
        account = connected[int(choice)]

    if not os.path.isfile(video_path):
        print(f"Video file not found: {video_path}")
        return

    # Derive title from filename
    base_name = os.path.splitext(os.path.basename(video_path))[0]
    title = base_name[:100]  # YouTube max title = 100 chars

    print(f"\n=== Upload Test ===")
    print(f"  Video:   {os.path.basename(video_path)}")
    print(f"  Title:   {title}")
    print(f"  Account: {account['name']}")
    print(f"  Type:    {content_type}")
    print(f"  Visibility: {visibility}")
    print()

    confirm = input("Proceed? (y/n): ").strip().lower()
    if confirm != "y":
        print("Cancelled")
        return

    # Add content to DB
    metadata = json.dumps({
        "title": title,
        "description": f"Reaction video — {title}",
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
        print("Content already exists in DB — checking for existing entry...")
        all_content = db.get_all_content()
        for c in all_content:
            if os.path.basename(c["file_path"]) == os.path.basename(video_path):
                content_id = c["id"]
                print(f"  Found existing: {content_id}")
                break
        if not content_id:
            print("Could not find or create content entry — aborting")
            return

    db.update_content(content_id, status="scheduled", metadata=metadata, account_id=account["id"])

    # Create upload job
    job_id = db.create_upload_job(
        content_id=content_id,
        account_id=account["id"],
    )

    print(f"\nContent ID: {content_id}")
    print(f"Job ID: {job_id}")
    print(f"\nStarting upload...\n")

    # Run the upload
    asyncio.run(_run_upload(db, job_id))


async def _run_upload(db, job_id):
    from core.uploader.worker import UploadWorker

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
            print(f"\n  [RETRY] Retrying (attempt {event.get('retry')}): {event.get('error')}")
        else:
            print(f"  [{etype}] {event}")

    worker = UploadWorker(
        db=db,
        workspace_path=WORKSPACE,
        on_event=on_event,
    )

    # Process just the one job
    job = db.get_upload_job(job_id)
    if not job:
        print("Job not found!")
        return

    await worker._process_job(job)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    cmd = sys.argv[1].lower()

    if cmd == "status":
        cmd_status()
    elif cmd == "setup":
        cmd_setup()
    elif cmd == "login":
        name = sys.argv[2] if len(sys.argv) > 2 else None
        cmd_login(name)
    elif cmd == "upload-long":
        vis = sys.argv[2] if len(sys.argv) > 2 else "private"
        cmd_upload(LONGFORM_VIDEO, "longform", visibility=vis)
    elif cmd == "upload-short":
        vis = sys.argv[2] if len(sys.argv) > 2 else "private"
        cmd_upload(SHORTS_VIDEO, "short", visibility=vis)
    else:
        print(f"Unknown command: {cmd}")
        print(__doc__)
