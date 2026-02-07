import sys
import os
import random

# Add project root to path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from core.video.animated_zoom import generate_zoom_keyframes, AnimatedZoomConfig

def visualize_zoom():
    print("Simulating Zoom Logic...")
    
    # 1. Create a fake RMS timeline
    # 0-2s: Silence
    # 2-5s: LOUD talking
    # 5-8s: Silence (Drift check)
    # 8-10s: Short burst
    # 10-20s: Long Silence
    
    fps = 10.0
    timeline = []
    
    for i in range(200): # 20 seconds
        t = i / fps
        mic_rms = 0.02
        
        if 2.0 <= t <= 5.0:
            mic_rms = 0.3 + random.uniform(-0.05, 0.05) # Loud
        elif 8.0 <= t <= 10.0:
            mic_rms = 0.2 + random.uniform(-0.05, 0.05) # Medium
            
        timeline.append((t, mic_rms, 0.0))
        
    # 2. Generate Keyframes
    config = AnimatedZoomConfig(
        min_zoom=1.0, 
        mic_solo_short_cap=2.0
    )
    
    keyframes = generate_zoom_keyframes(
        rms_timeline=timeline, 
        webcam_center=(960, 540), 
        video_width=1920, 
        video_height=1080, 
        fps=fps, 
        config=config
    )
    
    # 3. Visualize
    print(f"\nTime  | Mic  | Zoom Level | Visualization")
    print("-" * 60)
    
    prev_scale = 1.0
    
    for i, kf in enumerate(keyframes):
        t = kf.timestamp
        scale = kf.scale
        rms = timeline[min(i, len(timeline)-1)][1]
        
        # Determine bar length for zoom
        # Local scale 1.0 -> 0 chars
        # 2.0 -> 20 chars
        bar_len = int((scale - 1.0) * 40)
        bar = "#" * bar_len
        
        rms_str = "*" if rms > 0.08 else " "
        
        # Check for erratic jumps
        change = scale - prev_scale
        warning = "!!!" if abs(change) > 0.3 else ""
        
        print(f"{t:5.1f} | {rms:.2f}{rms_str}| {scale:.3f}      | {bar} {warning}")
        
        prev_scale = scale

if __name__ == "__main__":
    visualize_zoom()
