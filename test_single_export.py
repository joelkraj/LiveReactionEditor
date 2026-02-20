"""
Test the fixed compositor on a single clip from 17.mp4
"""
import sys
sys.path.insert(0, 'core')

from shorts_factory.compositor import export_clip
import os

# Test clip from 17.mp4 (pick a segment from markers)
video_path = r"C:\Users\Yeyian PC\Videos\ContentBot\shorts_factory\inbox\17.mp4"
output_dir = r"C:\Users\Yeyian PC\Videos\ContentBot\shorts_factory\exported"

# Ensure output dir exists
os.makedirs(output_dir, exist_ok=True)

# Pick a clip around 5 seconds (we tested at 5s)
clip_start = 3.0
clip_end = 8.0
output_path = os.path.join(output_dir, "test_fixed_crop.mp4")

print("Testing fixed desktop crop detection...")
print(f"Video: {video_path}")
print(f"Clip: {clip_start}-{clip_end}s")
print(f"Output: {output_path}")

success = export_clip(
    video_path=video_path,
    clip_start=clip_start,
    clip_end=clip_end,
    output_path=output_path,
    mic_track=0,
    desktop_track=1,
    mic_volume=1.0,
    desktop_volume=0.8,
    enable_captions=True,
    enable_face_zoom=False,
    caption_font_size=80,
    caption_font_name="Arial",
    whisper_model_size="base",
)

print(f"\n{'='*60}")
if success:
    print(f"✅ SUCCESS!")
    print(f"Output: {output_path}")
else:
    print(f"❌ FAILED!")
print(f"{'='*60}")
