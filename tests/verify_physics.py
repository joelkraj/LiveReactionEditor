import sys
import os
import random

# Add project root to path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from core.video.animated_zoom import generate_zoom_keyframes, AnimatedZoomConfig

def verify_physics():
    print("Verifying Physics Logic...")
    
    # Timeline with EXTREME jumps
    # 0-5s: Silence
    # 5-6s: SCREAMING (Max zoom -> 3.5x)
    # 6s: INSTANT Silence (Target -> 1.0x) - The test is here
    
    fps = 30.0
    timeline = []
    
    for i in range(300): # 10 seconds
        t = i / fps
        mic_rms = 0.02
        if 5.0 <= t <= 5.5:
             mic_rms = 0.8 # Massive spike
             
        timeline.append((t, mic_rms, 0.0))
        
    config = AnimatedZoomConfig(
        min_zoom=1.0, 
        mic_solo_short_cap=3.5 # Allow big zooms
    )
    
    keyframes = generate_zoom_keyframes(
        rms_timeline=timeline, 
        webcam_center=(960, 540), 
        video_width=1920, 
        video_height=1080, 
        fps=fps, 
        config=config
    )
    
    max_drop = 0.0
    prev_scale = 1.0
    
    print(f"\nTime  | Mic  | Scale  | Change")
    print("-" * 40)
    
    for kf in keyframes:
        change = kf.scale - prev_scale
        
        # Only print near the critical moment (5s - 7s)
        if 5.0 <= kf.timestamp <= 7.0:
            rms = timeline[int(kf.timestamp*fps)][1]
            marker = "!!!" if change < -0.01 else ""
            print(f"{kf.timestamp:4.2f} | {rms:.2f} | {kf.scale:.4f} | {change:+.4f} {marker}")
        
        if change < max_drop:
            max_drop = change
            
        prev_scale = kf.scale
        
    print("-" * 40)
    print(f"Max Scale Drop per frame: {max_drop:.5f}")
    
    if max_drop < -0.01:
        print("FAIL: Drop exceeded -0.01 limit!")
    else:
        print("PASS: Physics limits respected.")

if __name__ == "__main__":
    verify_physics()
