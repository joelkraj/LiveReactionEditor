"""
Tests for audio detector with dBFS thresholds and hysteresis.
"""

import pytest
import math
import numpy as np

from core.audio.detector import (
    AudioDetector, 
    calculate_rms, 
    rms_to_db, 
    db_to_linear,
    AudioMetrics
)
from core.audio.types import AudioState


class TestRMSCalculations:
    """Tests for RMS calculation functions."""
    
    def test_calculate_rms_zeros(self):
        """Test RMS of silence."""
        audio = np.zeros(16000, dtype=np.float32)
        assert calculate_rms(audio) == 0.0
        
    def test_calculate_rms_sine(self):
        """Test RMS of a sine wave (should be ~0.707 * amplitude)."""
        t = np.linspace(0, 1, 16000)
        audio = np.sin(2 * np.pi * 440 * t).astype(np.float32)
        rms = calculate_rms(audio)
        # RMS of sine wave = amplitude / sqrt(2) ≈ 0.707
        assert rms == pytest.approx(0.707, rel=0.01)
        
    def test_calculate_rms_empty(self):
        """Test RMS of empty array."""
        assert calculate_rms(np.array([])) == 0.0


class TestDBConversions:
    """Tests for dB conversion functions."""
    
    def test_rms_to_db_full_scale(self):
        """Test that RMS of 1.0 = 0 dB."""
        assert rms_to_db(1.0) == pytest.approx(0.0)
        
    def test_rms_to_db_half(self):
        """Test that RMS of 0.5 ≈ -6 dB."""
        assert rms_to_db(0.5) == pytest.approx(-6.02, rel=0.01)
        
    def test_rms_to_db_near_zero(self):
        """Test that very small RMS gives very negative dB."""
        db = rms_to_db(0.00001)
        assert db < -80
        
    def test_db_to_linear_roundtrip(self):
        """Test dB to linear roundtrip."""
        original = 0.3
        db = rms_to_db(original)
        back = db_to_linear(db)
        assert back == pytest.approx(original, rel=0.001)


class TestAudioDetectorBasic:
    """Basic audio detector tests."""
    
    def test_init(self):
        """Test detector initialization."""
        detector = AudioDetector(silence_threshold_db=-40.0)
        assert detector.silence_threshold_db == -40.0
        assert detector.is_active == False
        
    def test_detect_silence(self):
        """Test silence detection."""
        detector = AudioDetector(silence_threshold_db=-40.0)
        
        # Very quiet audio
        quiet = np.random.randn(1600).astype(np.float32) * 0.001
        state = detector.analyze(quiet)
        
        assert state.is_active == False
        assert state.intensity == "silent"
        
    def test_detect_activity(self):
        """Test activity detection."""
        detector = AudioDetector(silence_threshold_db=-40.0)
        
        # Loud audio
        loud = np.random.randn(1600).astype(np.float32) * 0.2
        state = detector.analyze(loud)
        
        assert state.is_active == True
        assert state.intensity in ("medium", "high")
        
    def test_empty_audio(self):
        """Test with empty audio."""
        detector = AudioDetector()
        state = detector.analyze(np.array([]))
        
        assert state.is_active == False
        assert state.rms == 0.0


class TestSpikeDetection:
    """Tests for spike (sudden volume increase) detection."""
    
    def test_detect_spike(self):
        """Test spike detection with sudden volume increase."""
        detector = AudioDetector(spike_threshold_db=6.0)
        
        # First quiet
        quiet = np.random.randn(1600).astype(np.float32) * 0.01
        detector.analyze(quiet)
        
        # Then loud (10x increase = +20dB spike)
        loud = np.random.randn(1600).astype(np.float32) * 0.3
        state = detector.analyze(loud)
        
        assert state.is_spike == True
        
    def test_no_spike_gradual(self):
        """Test no spike with gradual increase."""
        detector = AudioDetector(spike_threshold_db=6.0)
        
        # Gradual increase
        for level in [0.01, 0.02, 0.03, 0.04, 0.05]:
            audio = np.random.randn(1600).astype(np.float32) * level
            state = detector.analyze(audio)
            
        # Final check should not be a spike
        assert state.is_spike == False


class TestHysteresis:
    """Tests for hysteresis in activity detection."""
    
    def test_hysteresis_prevents_flapping(self):
        """Test that hysteresis prevents rapid state changes."""
        detector = AudioDetector(
            silence_threshold_db=-40.0,
            hysteresis_db=3.0
        )
        
        # Start with loud audio
        loud = np.random.randn(1600).astype(np.float32) * 0.1
        state = detector.analyze(loud)
        assert state.is_active == True
        
        # Slight decrease (but not enough to trigger inactive with hysteresis)
        medium = np.random.randn(1600).astype(np.float32) * 0.02
        state = detector.analyze(medium)
        # Should still be active due to hysteresis
        assert state.is_active == True
        
        # Drop to silence
        quiet = np.random.randn(1600).astype(np.float32) * 0.001
        state = detector.analyze(quiet)
        assert state.is_active == False


class TestIntensityLevels:
    """Tests for intensity classification."""
    
    def test_intensity_silent(self):
        """Test silent intensity."""
        detector = AudioDetector()
        audio = np.random.randn(1600).astype(np.float32) * 0.0001
        state = detector.analyze(audio)
        assert state.intensity == "silent"
        
    def test_intensity_low(self):
        """Test low intensity."""
        detector = AudioDetector()
        audio = np.random.randn(1600).astype(np.float32) * 0.01
        state = detector.analyze(audio)
        assert state.intensity == "low"
        
    def test_intensity_high(self):
        """Test high intensity."""
        detector = AudioDetector()
        audio = np.random.randn(1600).astype(np.float32) * 0.3
        state = detector.analyze(audio)
        assert state.intensity == "high"


class TestReset:
    """Tests for detector reset."""
    
    def test_reset(self):
        """Test detector reset."""
        detector = AudioDetector()
        
        # Analyze some audio
        audio = np.random.randn(1600).astype(np.float32) * 0.1
        detector.analyze(audio)
        
        assert detector.is_active == True
        
        detector.reset()
        
        assert detector.is_active == False


class TestAudioMetricsLegacy:
    """Tests for legacy AudioMetrics compatibility."""
    
    def test_from_audio_state(self):
        """Test creating AudioMetrics from AudioState."""
        state = AudioState(
            rms=0.1,
            db=-20.0,
            is_active=True,
            is_spike=False,
            intensity="medium"
        )
        
        metrics = AudioMetrics.from_audio_state(state, peak=0.15)
        
        assert metrics.rms == 0.1
        assert metrics.peak == 0.15
        assert metrics.is_silent == False
        assert metrics.is_spike == False


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
