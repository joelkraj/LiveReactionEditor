#!/usr/bin/env python3
import sys
sys.path.insert(0, '.')

# Mock the export to capture the FFmpeg command
import subprocess
from unittest.mock import patch

# Capture the actual FFmpeg call
original_run = subprocess.run
captured_cmd = None

def capture_run(cmd, **kwargs):
    global captured_cmd
    captured_cmd = cmd
    # Don't actually run FFmpeg
    class FakeResult:
        returncode = 0
        stderr = b''
    return FakeResult()

with patch('subprocess.run', capture_run):
    from core.shorts_factory.compositor import export_clip
    import logging
    logging.basicConfig(level=logging.INFO, format='%(message)s')
    
    result = export_clip(
        r'C:\Users\Yeyian PC\Videos\ContentBot\shorts_factory\inbox\17.mp4',
        289, 319,
        r'C:\Users\Yeyian PC\Videos\ContentBot\shorts_factory\exported\test.mp4',
        mic_track=0, desktop_track=1
    )

# Print the filter_complex
if captured_cmd:
    for i, arg in enumerate(captured_cmd):
        if '-filter_complex' in arg:
            print(f"Filter complex ({i}):")
            print(captured_cmd[i+1])
            break
else:
    print("No command captured")
