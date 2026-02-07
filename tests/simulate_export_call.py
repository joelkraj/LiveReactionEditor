import sys
import os
import logging

# Add project root to path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

# from editor_api import export_video
# We need to mock cv2 logic INSIDE export_video that actually opens the file
# BUT if cv2 is installed, we can just let it fail on "dummy.mp4" naturally
# Let's try to just mock the VideoCapture to return dummy values

import cv2
from unittest.mock import MagicMock

# Mock VideoCapture to return valid FPS/Dims
cv2.VideoCapture = MagicMock()
cv2.VideoCapture.return_value.get.side_effect = lambda x: 30.0 if x == 5 else (1920.0 if x == 3 else 1080.0)

from editor_api import export_video

# Setup console logging
logging.basicConfig(level=logging.INFO)

def simulate_export():
    print("Simulating Export Call...")
    
    # Fake RMS timeline
    timeline = []
    for i in range(100):
        t = i / 30.0
        timeline.append([t, 0.2, 0.0])
        
    # Fake Segments
    segments = [{
        "start": 0.0, "end": 3.0, "scale": 1.0
    }]
    
    # Call export (mocks will prevent actual FFmpeg execution, but we'll see the logs before that)
    try:
        export_video(
            video_path="dummy.mp4",
            output_path="output.mp4",
            segments=segments,
            super_export=True,  # THIS IS KEY
            rms_timeline=timeline,
            max_zoom=2.0
        )
    except Exception as e:
        # Expected to fail at FFmpeg or CV2 stage, but we just want logs
        print(f"Export stopped (expected): {e}")

if __name__ == "__main__":
    simulate_export()
