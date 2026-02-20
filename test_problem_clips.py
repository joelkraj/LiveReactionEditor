"""
Re-export the 4 problematic clips with updated compositor.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from core.shorts_factory.session_db import SFDatabase
from core.shorts_factory.factory_api import cmd_export_clips

WORKSPACE = r"C:\Users\Yeyian PC\Videos\ContentBot"
DB_PATH = r"C:\Users\Yeyian PC\Videos\ContentBot\lre.db"

# Problematic clip timestamps
problem_times = [
    289,   # clip 006 - Missing caption context
    2640,  # clip 032 - Completely missed video
    2789,  # clip 034 - Not centered, too zoomed
    2937,  # clip 037 - Missing entire video
]

db = SFDatabase(DB_PATH)
sessions = db.get_all_sessions()
session_id = sessions[0]["id"]
clips = db.get_clips(session_id)

# Find the clips
problem_clips = []
for t in problem_times:
    matching = [c for c in clips if abs(c["clip_start"] - t) < 10]
    if matching:
        problem_clips.append(matching[0])
        print(f"Found clip @ {matching[0]['clip_start']}s (target {t}s)")

print(f"\nRe-exporting {len(problem_clips)} problematic clips...")

cmd_export_clips(
    workspace_path=WORKSPACE,
    session_id=session_id,
    clip_ids=[c["id"] for c in problem_clips],
    mic_track=0,
    desktop_track=1,
    mic_volume=1.0,
    desktop_volume=0.8,
    enable_captions=True,
    enable_face_zoom=True,
    caption_font_size=80,
    caption_font_name="Komika Axis",
    whisper_model_size="base"
)

print("\nDone - check exported folder")
