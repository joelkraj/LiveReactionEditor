import os
import json
import subprocess
import sys

VIDEO_PATH = r"C:\Users\Yeyian PC\Videos\2026-01-21_10-21-16.mp4"
OUTPUT_PATH = "test_zoom_export.mp4"
SEGMENTS_FILE = "test_segments.json"

def run_cmd(args):
    print(f"Running: {' '.join(args)}")
    res = subprocess.run(args, capture_output=True, text=True)
    if res.returncode != 0:
        print("ERROR:")
        print(res.stderr)
        sys.exit(1)
    return res.stdout

def main():
    print("=== 1. Analyze Video (Progressive Zoom) ===")
    zoom_config = {
        "max_zoom": 2.5,
        "zoom_step_up": 20, # 20% step up
        "silence_threshold": 0.05
    }
    
    # We mock regions (just full screen or a center box)
    # 1920x1080 video. Let's say webcam is top right.
    webcam_region = {
        "id": "test",
        "x": 1400, "y": 50, "w": 480, "h": 360,
        "start_time": 0, "end_time": 1000
    }
    
    cmd_analyze = [
        "python", "editor_api.py", "analyze",
        "--video", VIDEO_PATH,
        "--zoom-config", json.dumps(zoom_config),
        "--mic-track", "0",
        "--desktop-track", "-1"
    ]
    
    out_analyze = run_cmd(cmd_analyze)
    try:
        res_analyze = json.loads(out_analyze)
    except:
        print("Failed to parse analyze output:", out_analyze)
        sys.exit(1)
        
    if not res_analyze.get("success"):
        print("Analyze failed:", res_analyze)
        sys.exit(1)
        
    segments = res_analyze.get("segments", [])
    print(f"Generated {len(segments)} segments.")
    
    # Check for zooms
    zooms = [s for s in segments if s.get("zoom_applied")]
    print(f"Segments with zoom: {len(zooms)}")
    if zooms:
        print("Sample Zoom:", zooms[0])
        
    # Save segments for export
    with open(SEGMENTS_FILE, 'w') as f:
        json.dump(segments, f)
        
    print("\n=== 2. Export Video ===")
    cmd_export = [
        "python", "editor_api.py", "export",
        "--video", VIDEO_PATH,
        "--output", OUTPUT_PATH,
        "--segments-file", SEGMENTS_FILE,
        "--webcam-region", json.dumps(webcam_region)
    ]
    
    # Run export (might take time)
    # We will just run it and print valid output lines (progress)
    process = subprocess.Popen(cmd_export, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    
    while True:
        line = process.stdout.readline()
        if not line and process.poll() is not None:
            break
        if line:
            print(line.strip())
            
    if process.returncode == 0:
        print("\nSUCCESS: Export completed.")
    else:
        print("\nERROR: Export failed.")
        print(process.stderr.read())

if __name__ == "__main__":
    main()
