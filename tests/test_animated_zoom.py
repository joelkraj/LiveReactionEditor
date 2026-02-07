"""
Tests for animated zoom system with bouncy easing and dynamic caps.
"""

import pytest
import numpy as np
from typing import List, Tuple

from core.video.animated_zoom import (
    AnimatedZoomConfig,
    ZoomKeyframe,
    MicSoloTracker,
    EasingType,
    get_zoom_cap,
    ease_snap_in,
    ease_bounce_out,
    interpolate_zoom,
    generate_zoom_keyframes,
    keyframes_to_ffmpeg_expr,
    build_zoompan_filter,
)


class TestAnimatedZoomConfig:
    """Tests for AnimatedZoomConfig dataclass."""
    
    def test_defaults(self):
        """Test default configuration values."""
        config = AnimatedZoomConfig()
        
        assert config.attack_duration == 0.08
        assert config.release_duration == 0.35
        assert config.desktop_active_cap == 1.2
        assert config.mic_solo_short_cap == 2.0
        assert config.mic_solo_medium_cap == 2.5
        assert config.mic_solo_long_cap == 3.5
    
    def test_custom_config(self):
        """Test custom configuration."""
        config = AnimatedZoomConfig(
            attack_duration=0.1,
            mic_solo_long_cap=4.0
        )
        
        assert config.attack_duration == 0.1
        assert config.mic_solo_long_cap == 4.0


class TestMicSoloTracker:
    """Tests for MicSoloTracker class."""
    
    def test_initial_state(self):
        """Test tracker starts with zero duration."""
        tracker = MicSoloTracker()
        assert tracker.get_duration() == 0.0
    
    def test_solo_tracking(self):
        """Test tracking mic solo periods."""
        tracker = MicSoloTracker(desktop_rms_threshold=0.05)
        
        # Mic active, desktop silent = solo
        duration = tracker.update(0.0, mic_rms=0.2, desktop_rms=0.01)
        assert duration == 0.0  # Just started
        
        duration = tracker.update(1.0, mic_rms=0.2, desktop_rms=0.01)
        assert duration == 1.0  # 1 second of solo
        
        duration = tracker.update(3.0, mic_rms=0.2, desktop_rms=0.01)
        assert duration == 3.0  # 3 seconds of solo
    
    def test_solo_interrupted_by_desktop(self):
        """Test solo tracking resets when desktop becomes active."""
        tracker = MicSoloTracker()
        
        # Start solo
        tracker.update(0.0, mic_rms=0.2, desktop_rms=0.01)
        tracker.update(2.0, mic_rms=0.2, desktop_rms=0.01)
        
        # Desktop becomes active - should reset
        duration = tracker.update(2.5, mic_rms=0.2, desktop_rms=0.15)
        assert duration == 0.0
    
    def test_solo_interrupted_by_silence(self):
        """Test solo tracking resets when mic goes silent."""
        tracker = MicSoloTracker()
        
        # Start solo
        tracker.update(0.0, mic_rms=0.2, desktop_rms=0.01)
        tracker.update(2.0, mic_rms=0.2, desktop_rms=0.01)
        
        # Mic goes silent - should reset
        duration = tracker.update(2.5, mic_rms=0.01, desktop_rms=0.01)
        assert duration == 0.0
    
    def test_reset(self):
        """Test manual reset."""
        tracker = MicSoloTracker()
        
        tracker.update(0.0, mic_rms=0.2, desktop_rms=0.01)
        tracker.update(5.0, mic_rms=0.2, desktop_rms=0.01)
        
        tracker.reset()
        assert tracker.get_duration() == 0.0


class TestZoomCapTiers:
    """Tests for dynamic zoom cap logic."""
    
    def test_desktop_active_cap(self):
        """Test desktop active caps zoom at 1.2x."""
        config = AnimatedZoomConfig()
        
        cap = get_zoom_cap(
            mic_solo_duration=10.0,  # Long solo, but...
            desktop_active=True,      # Desktop is active
            config=config
        )
        
        assert cap == 1.2
    
    def test_short_solo_cap(self):
        """Test < 6 seconds solo caps at 2.0x."""
        config = AnimatedZoomConfig()
        
        cap = get_zoom_cap(
            mic_solo_duration=3.0,
            desktop_active=False,
            config=config
        )
        
        assert cap == 2.0
    
    def test_medium_solo_cap(self):
        """Test 6-9 seconds solo caps at 2.5x."""
        config = AnimatedZoomConfig()
        
        cap = get_zoom_cap(
            mic_solo_duration=7.5,
            desktop_active=False,
            config=config
        )
        
        assert cap == 2.5
    
    def test_long_solo_cap(self):
        """Test > 9 seconds solo caps at 3.5x."""
        config = AnimatedZoomConfig()
        
        cap = get_zoom_cap(
            mic_solo_duration=12.0,
            desktop_active=False,
            config=config
        )
        
        assert cap == 3.5
    
    def test_boundary_conditions(self):
        """Test exact boundary values."""
        config = AnimatedZoomConfig()
        
        # Exactly 6 seconds = medium tier
        cap = get_zoom_cap(6.0, False, config)
        assert cap == 2.5
        
        # Exactly 9 seconds = long tier
        cap = get_zoom_cap(9.0, False, config)
        assert cap == 3.5


class TestEasingFunctions:
    """Tests for easing/animation curves."""
    
    def test_ease_snap_in_start(self):
        """Test snap-in starts at 0."""
        result = ease_snap_in(0.0)
        assert result == pytest.approx(0.0, abs=0.01)
    
    def test_ease_snap_in_end(self):
        """Test snap-in ends at 1."""
        result = ease_snap_in(1.0)
        assert result == 1.0
    
    def test_ease_snap_in_overshoots(self):
        """Test snap-in overshoots before settling."""
        # Check middle of animation for overshoot
        result = ease_snap_in(0.3, overshoot=0.12)
        assert result > 1.0  # Should overshoot
    
    def test_ease_bounce_out_start(self):
        """Test bounce-out starts at 1."""
        result = ease_bounce_out(0.0)
        assert result == 1.0
    
    def test_ease_bounce_out_end(self):
        """Test bounce-out ends at 0."""
        result = ease_bounce_out(1.0)
        assert result == 0.0
    
    def test_interpolate_zoom_linear(self):
        """Test linear interpolation."""
        result = interpolate_zoom(1.0, 2.0, 0.5, EasingType.LINEAR)
        assert result == 1.5
    
    def test_interpolate_zoom_snap_in(self):
        """Test snap-in interpolation."""
        # At 50% progress with snap-in, should be ahead of linear
        result = interpolate_zoom(1.0, 2.0, 0.5, EasingType.SNAP_IN)
        assert result > 1.5  # Snap-in is faster at start


class TestZoomKeyframeGeneration:
    """Tests for keyframe generation from RMS timeline."""
    
    @pytest.fixture
    def quiet_rms_timeline(self) -> List[Tuple[float, float, float]]:
        """RMS timeline with quiet audio."""
        return [(i * 0.1, 0.02, 0.01) for i in range(100)]  # 10 seconds
    
    @pytest.fixture
    def loud_rms_timeline(self) -> List[Tuple[float, float, float]]:
        """RMS timeline with loud mic audio."""
        timeline = []
        for i in range(100):
            t = i * 0.1
            # Loud spike at t=2-4
            if 2.0 <= t < 4.0:
                mic_rms = 0.3
            else:
                mic_rms = 0.02
            timeline.append((t, mic_rms, 0.01))
        return timeline
    
    @pytest.fixture
    def desktop_active_timeline(self) -> List[Tuple[float, float, float]]:
        """RMS timeline with desktop audio active."""
        return [(i * 0.1, 0.3, 0.2) for i in range(100)]
    
    def test_quiet_generates_no_zoom(self, quiet_rms_timeline):
        """Test quiet audio generates no significant zoom."""
        keyframes = generate_zoom_keyframes(
            rms_timeline=quiet_rms_timeline,
            webcam_center=(960, 540),
            fps=30.0
        )
        
        # All keyframes should be at or near scale 1.0
        for kf in keyframes:
            assert kf.scale <= 1.01
    
    def test_loud_generates_zoom(self, loud_rms_timeline):
        """Test loud audio generates zooms."""
        keyframes = generate_zoom_keyframes(
            rms_timeline=loud_rms_timeline,
            webcam_center=(960, 540),
            fps=30.0
        )
        
        # Should have some zoomed keyframes during loud section
        zoomed = [kf for kf in keyframes if kf.scale > 1.1]
        assert len(zoomed) > 0
    
    def test_desktop_active_caps_zoom(self, desktop_active_timeline):
        """Test desktop audio caps zoom at 1.2x."""
        keyframes = generate_zoom_keyframes(
            rms_timeline=desktop_active_timeline,
            webcam_center=(960, 540),
            fps=30.0
        )
        
        # All zooms should be capped at 1.2
        for kf in keyframes:
            assert kf.scale <= 1.25  # Small margin for float precision
    
    def test_keyframes_have_correct_timestamps(self, loud_rms_timeline):
        """Test keyframes are generated at correct FPS intervals."""
        fps = 30.0
        keyframes = generate_zoom_keyframes(
            rms_timeline=loud_rms_timeline,
            webcam_center=(960, 540),
            fps=fps
        )
        
        if len(keyframes) >= 2:
            # Check timestamp interval
            dt = keyframes[1].timestamp - keyframes[0].timestamp
            expected_dt = 1.0 / fps
            assert dt == pytest.approx(expected_dt, rel=0.01)


class TestFFmpegFilterGeneration:
    """Tests for FFmpeg filter string generation."""
    
    def test_empty_keyframes(self):
        """Test handling of empty keyframes."""
        zoom, x, y = keyframes_to_ffmpeg_expr([], 1920, 1080, 30.0)
        
        assert zoom == "1"
        assert x == "iw/2"
        assert y == "ih/2"
    
    def test_single_keyframe(self):
        """Test handling of single keyframe."""
        keyframes = [ZoomKeyframe(timestamp=0.0, scale=1.5, center_x=960, center_y=540)]
        zoom, x, y = keyframes_to_ffmpeg_expr(keyframes, 1920, 1080, 30.0)
        
        assert "1.5" in zoom
    
    def test_build_zoompan_filter(self):
        """Test complete zoompan filter building."""
        keyframes = [
            ZoomKeyframe(timestamp=0.0, scale=1.0, center_x=960, center_y=540),
            ZoomKeyframe(timestamp=1.0, scale=1.5, center_x=960, center_y=540),
        ]
        
        filter_str = build_zoompan_filter(keyframes, 1920, 1080, 30.0)
        
        assert "zoompan=" in filter_str
        assert "1920x1080" in filter_str
        assert "fps=30" in filter_str


class TestIntegration:
    """Integration tests for the animated zoom system."""
    
    def test_full_pipeline(self):
        """Test full keyframe generation and filter building."""
        # Create realistic RMS timeline
        timeline = []
        for i in range(300):  # 30 seconds at 10 Hz
            t = i * 0.1
            # Simulate speaking pattern
            if 5 <= t < 10:
                mic_rms = 0.25 + 0.1 * np.sin(t * 5)
            elif 15 <= t < 18:
                mic_rms = 0.35
            else:
                mic_rms = 0.03
            desktop_rms = 0.02
            timeline.append((t, mic_rms, desktop_rms))
        
        # Generate keyframes
        keyframes = generate_zoom_keyframes(
            rms_timeline=timeline,
            webcam_center=(1520, 680),
            video_width=1920,
            video_height=1080,
            fps=30.0
        )
        
        # Build filter
        filter_str = build_zoompan_filter(keyframes, 1920, 1080, 30.0)
        
        # Verify output
        assert len(keyframes) > 0
        assert "zoompan=" in filter_str
    
    def test_trigger_function_integration(self):
        """Test integration with trigger detection."""
        timeline = [(i * 0.1, 0.25, 0.02) for i in range(100)]
        
        # Mock trigger function - active at t=5
        def trigger_active(timestamp: float) -> bool:
            return 5.0 <= timestamp < 9.0
        
        keyframes = generate_zoom_keyframes(
            rms_timeline=timeline,
            webcam_center=(960, 540),
            fps=30.0,
            trigger_active_func=trigger_active
        )
        
        # Keyframes during trigger should be capped at 1.2
        for kf in keyframes:
            if 5.0 <= kf.timestamp < 9.0:
                assert kf.scale <= 1.25


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
