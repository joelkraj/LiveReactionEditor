"""
Test multi-sample desktop crop detection on problematic clips.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from core.shorts_factory.session_db import SFDatabase
from core.shorts_factory.factory_api import cmd_export_clips

WORKSPACE = r"C:\Users\Yeyian PC\Videos\ContentBot"
DB_PATH = r"C:\Users\Yeyian PC\Videos\ContentBot\lre.db"

# Get the problematic clips
db = SFDatabase(DB_PATH)
sessions = db.get_all_sessions()
session_id = sessions[0]["id"]  # Latest session
clips = db.get_clips(session_id)

# Find clip around 2640s (the one that missed video completely)
clip_032 = [c for c in clips if 2630 < c["clip_start"] < 2650]
if not clip_032:
    print("Could not find clip around 2640s")
    print(f"Available clips: {[(c['clip_start'], c['clip_end']) for c in clips[:5]]}")
    sys.exit(1)
clip_032 = clip_032[0]
print(f"Testing clip 032: {clip_032['clip_start']}-{clip_032['clip_end']}s")

# Export just this one clip with multi-sample detection
cmd_export_clips(
    workspace_path=WORKSPACE,
    session_id=session_id,
    clip_ids=[clip_032["id"]],
    mic_track=0,
    desktop_track=1,
    mic_volume=1.0,
    desktop_volume=0.8,
    enable_captions=False,  # Skip captions for faster test
    enable_face_zoom=False,
    caption_font_size=80,
    caption_font_name="Komika Axis",
    whisper_model_size="base"
)

print("\nDone - check exported folder for updated clip")
