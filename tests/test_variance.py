import sys
import os
import random

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from core.video.animated_zoom import generate_zoom_keyframes, AnimatedZoomConfig

def test_variance():
    print("Testing Target Variance...")
    
    # Timeline with NOISY speech (simulating natural talking)
    # RMS oscillates around the threshold with occasional dips
    
    fps = 30.0
    timeline = []
    
    for i in range(300): # 10 seconds
        t = i / fps
        
        # Base level above threshold + random noise
        # This simulates someone talking normally with natural volume variation
        base_rms = 0.15  # Above 0.08 threshold
        noise = random.uniform(-0.1, 0.1)  # Noise can dip below threshold
        mic_rms = max(0.01, base_rms + noise)
             
        timeline.append((t, mic_rms, 0.0))
        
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
    
    # Count how many frames are near 1.0x (indicating random resets)
    floor_count = sum(1 for kf in keyframes if kf.scale < 1.1)
    high_count = sum(1 for kf in keyframes if kf.scale >= 1.5)
    
    print(f"\nTotal Frames: {len(keyframes)}")
    print(f"Frames at Floor (<1.1x): {floor_count}")
    print(f"Frames High (>=1.5x): {high_count}")
    
    # Sample some scales
    print("\nSample Scales (every 1s):")
    for i in range(0, 10):
        idx = int(i * fps)
        kf = keyframes[idx]
        rms = timeline[idx][1]
        print(f"  t={kf.timestamp:.1f}s, RMS={rms:.3f}, Scale={kf.scale:.3f}")
    
    if floor_count > 50:  # More than ~16% at floor is bad
        print("\nFAIL: Too many frames at floor (target variance issue)")
    else:
        print("\nPASS: Target variance controlled")

if __name__ == "__main__":
    test_variance()
