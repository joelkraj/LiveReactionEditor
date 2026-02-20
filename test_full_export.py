"""
Test full shorts factory pipeline with updated compositor.
"""
import sys
import os
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

from core.shorts_factory.factory_api import cmd_analyze_session, cmd_export_clips
from core.shorts_factory.session_db import SFDatabase

WORKSPACE = r"C:\Users\Yeyian PC\Videos\ContentBot"
VIDEO = r"C:\Users\Yeyian PC\Videos\ContentBot\shorts_factory\inbox\feb18_3.mp4"

print("=" * 60)
print("Testing full shorts factory pipeline")
print("=" * 60)
print(f"Video: {VIDEO}")
print(f"Workspace: {WORKSPACE}")
print()

# Step 1: Analyze session
print("Step 1: Analyzing session (detecting clips)...")
cmd_analyze_session(
    workspace_path=WORKSPACE,
    video_path=VIDEO,
    mic_track=0,
    desktop_track=1
)

# Step 2: Get clips from DB
db_path = os.path.join(WORKSPACE, "lre.db")
db = SFDatabase(db_path)
sessions = db.get_all_sessions()
if not sessions:
    print("ERROR: No sessions found")
    sys.exit(1)

session_id = sessions[0]["id"]
clips = db.get_clips(session_id)
print(f"\nFound {len(clips)} clips in session {session_id}")

if not clips:
    print("No clips detected - check marker file or audio detection")
    sys.exit(1)

# Step 3: Export all clips
print(f"\nStep 2: Exporting {len(clips)} clips with updated compositor...")
clip_ids = [c["id"] for c in clips]

cmd_export_clips(
    workspace_path=WORKSPACE,
    session_id=session_id,
    clip_ids=clip_ids,
    mic_track=0,
    desktop_track=1,
    mic_volume=1.0,
    desktop_volume=0.8,
    enable_captions=True,
    enable_face_zoom=True,
    caption_font_size=80,
    caption_font_name="Komika Axis",
    whisper_model_size="base",
    auto_detect_player=True
)

print("\n" + "=" * 60)
print("DONE - Check exported/ folder for results")
print("=" * 60)
