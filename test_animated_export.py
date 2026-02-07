"""
Test script for animated zoom export.
Run this to verify the new export system with a real video.
"""

import os
import sys
import logging

# Setup logging
logging.basicConfig(level=logging.INFO, format='%(levelname)s - %(message)s')
log = logging.getLogger(__name__)

# Add project to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.video.loader import load_video
from core.video.analyzer import OfflineAnalyzer
from core.video.animated_zoom import AnimatedZoomConfig, generate_zoom_keyframes
from core.video.animated_exporter import export_with_animated_zoom
from core.video.triggers import TriggerDetector


def extract_audio_for_analysis(video_path: str, output_path: str, track_idx: int = 0) -> bool:
    """Extract audio track from video for RMS analysis."""
    import subprocess
    
    cmd = [
        "ffmpeg", "-y",
        "-i", video_path,
        "-map", f"0:a:{track_idx}",
        "-ar", "16000",
        "-ac", "1",
        "-f", "f32le",
        output_path
    ]
    
    result = subprocess.run(cmd, capture_output=True, text=True)
    return result.returncode == 0


def test_animated_export(
    input_path: str,
    output_path: str = None,
    duration_limit: float = 60.0,  # Process first 60 seconds for testing
):
    """
    Test the animated zoom export with a real video.
    
    Args:
        input_path: Path to input video
        output_path: Path for output (default: adds _animated suffix)
        duration_limit: How much of the video to process (for quick testing)
    """
    import numpy as np
    import tempfile
    
    if not os.path.exists(input_path):
        log.error(f"Input video not found: {input_path}")
        return False
    
    # Generate output path if not specified
    if output_path is None:
        base, ext = os.path.splitext(input_path)
        output_path = f"{base}_animated_test{ext}"
    
    log.info(f"Testing animated export")
    log.info(f"Input: {input_path}")
    log.info(f"Output: {output_path}")
    
    # Load video info
    video = load_video(input_path)
    log.info(f"Video: {video.width}x{video.height} @ {video.fps:.1f}fps, {video.duration:.1f}s")
    log.info(f"Audio tracks: {len(video.audio_tracks)}")
    
    for i, track in enumerate(video.audio_tracks):
        log.info(f"  Track {i}: {track}")
    
    # Extract mic audio for analysis
    with tempfile.TemporaryDirectory() as temp_dir:
        mic_audio_path = os.path.join(temp_dir, "mic.raw")
        desktop_audio_path = os.path.join(temp_dir, "desktop.raw")
        
        log.info("Extracting mic audio...")
        if not extract_audio_for_analysis(input_path, mic_audio_path, track_idx=0):
            log.error("Failed to extract mic audio")
            return False
        
        # Load mic audio
        mic_audio = np.fromfile(mic_audio_path, dtype=np.float32)
        log.info(f"Mic audio: {len(mic_audio)} samples ({len(mic_audio) / 16000:.1f}s)")
        
        # Try to extract desktop audio
        desktop_audio = None
        if len(video.audio_tracks) > 1:
            log.info("Extracting desktop audio...")
            if extract_audio_for_analysis(input_path, desktop_audio_path, track_idx=1):
                desktop_audio = np.fromfile(desktop_audio_path, dtype=np.float32)
                log.info(f"Desktop audio: {len(desktop_audio)} samples")
        
        # Limit duration for testing
        samples_to_process = int(min(duration_limit, video.duration) * 16000)
        mic_audio = mic_audio[:samples_to_process]
        if desktop_audio is not None:
            desktop_audio = desktop_audio[:samples_to_process]
        
        # Analyze audio
        log.info("Analyzing audio...")
        analyzer = OfflineAnalyzer(sample_rate_hz=10.0)  # 10 Hz sampling
        analysis = analyzer.analyze(mic_audio, desktop_audio, audio_sample_rate=16000)
        
        log.info(f"Analysis: {len(analysis.rms_timeline)} samples, {len(analysis.spike_timestamps)} spikes")
        
        # Determine webcam region (for testing, use bottom-right corner)
        webcam_center = (
            int(video.width * 0.8),  # 80% from left
            int(video.height * 0.65)  # 65% from top
        )
        log.info(f"Webcam center: {webcam_center}")
        
        # Configure zoom
        zoom_config = AnimatedZoomConfig(
            attack_duration=0.08,      # Quick snap
            release_duration=0.35,     # Bouncy release
            desktop_active_cap=1.2,
            mic_solo_short_cap=2.0,
            mic_solo_medium_cap=2.5,
            mic_solo_long_cap=3.5,
        )
        
        # Generate keyframes for preview
        log.info("Generating zoom keyframes...")
        keyframes = generate_zoom_keyframes(
            rms_timeline=analysis.rms_timeline,
            webcam_center=webcam_center,
            video_width=video.width,
            video_height=video.height,
            fps=video.fps,
            config=zoom_config,
        )
        
        # Preview some keyframes
        zoomed_kf = [kf for kf in keyframes if kf.scale > 1.05]
        log.info(f"Generated {len(keyframes)} keyframes, {len(zoomed_kf)} with zoom > 1.05")
        
        if zoomed_kf:
            log.info("Sample zoomed keyframes:")
            for kf in zoomed_kf[:5]:
                log.info(f"  t={kf.timestamp:.2f}s: scale={kf.scale:.2f}, intensity={kf.intensity:.3f}")
        
        # Run export
        log.info("Exporting video with animated zoom...")
        
        def on_progress(progress: float, stage: str):
            print(f"\r[{int(progress*100):3d}%] {stage}", end="", flush=True)
        
        result = export_with_animated_zoom(
            video_path=input_path,
            output_path=output_path,
            rms_timeline=analysis.rms_timeline,
            webcam_center=webcam_center,
            mic_track=0,
            desktop_track=1 if len(video.audio_tracks) > 1 else -1,
            mic_volume=1.0,
            desktop_volume=1.0,
            video_width=video.width,
            video_height=video.height,
            fps=video.fps,
            zoom_config=zoom_config,
            on_progress=on_progress,
        )
        
        print()  # Newline after progress
        
        if result["success"]:
            log.info(f"Export successful!")
            log.info(f"  Output: {result['output_path']}")
            log.info(f"  Duration: {result['duration']:.1f}s")
            log.info(f"  Encoder: {result['encoder_used']}")
            log.info(f"  Keyframes: {result.get('keyframe_count', 'N/A')}")
            return True
        else:
            log.error(f"Export failed: {result['error']}")
            return False


if __name__ == "__main__":
    # Default test video
    test_video = r"C:\Users\Yeyian PC\Videos\2026-01-28 18-58-46.mp4"
    
    if len(sys.argv) > 1:
        test_video = sys.argv[1]
    
    output_video = None
    if len(sys.argv) > 2:
        output_video = sys.argv[2]
    
    success = test_animated_export(test_video, output_video)
    sys.exit(0 if success else 1)
