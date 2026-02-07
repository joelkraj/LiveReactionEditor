"""
Tests for ring buffer and audio detection.
"""

import pytest
import numpy as np

from core.audio.ringbuffer import RingBuffer
from core.audio.detector import AudioDetector, AudioMetrics


class TestRingBuffer:
    """Tests for RingBuffer class."""
    
    def test_init(self):
        """Test buffer initialization."""
        buffer = RingBuffer(duration_seconds=10.0, sample_rate=16000)
        assert buffer.max_samples == 160000
        assert buffer.duration == 0.0
        
    def test_write_and_read(self):
        """Test writing and reading audio."""
        buffer = RingBuffer(duration_seconds=5.0, sample_rate=16000)
        
        # Write 1 second of audio
        audio = np.random.randn(16000).astype(np.float32)
        buffer.write(audio)
        
        assert buffer.duration == 1.0
        
        # Read back
        result = buffer.read()
        assert len(result) == 16000
        np.testing.assert_array_almost_equal(result, audio)
        
    def test_write_wrap_around(self):
        """Test buffer wrapping."""
        buffer = RingBuffer(duration_seconds=1.0, sample_rate=16000)
        
        # Write 2 seconds (will wrap)
        audio1 = np.ones(16000, dtype=np.float32) * 1.0
        audio2 = np.ones(16000, dtype=np.float32) * 2.0
        
        buffer.write(audio1)
        buffer.write(audio2)
        
        # Should only have the second audio
        result = buffer.read()
        assert len(result) == 16000
        np.testing.assert_array_almost_equal(result, audio2)
        
    def test_read_duration(self):
        """Test reading specific duration."""
        buffer = RingBuffer(duration_seconds=10.0, sample_rate=16000)
        
        # Write 3 seconds
        audio = np.random.randn(48000).astype(np.float32)
        buffer.write(audio)
        
        # Read last 1 second
        result = buffer.read(duration=1.0)
        assert len(result) == 16000
        np.testing.assert_array_almost_equal(result, audio[-16000:])
        
    def test_clear(self):
        """Test buffer clearing."""
        buffer = RingBuffer(duration_seconds=5.0, sample_rate=16000)
        
        buffer.write(np.random.randn(16000).astype(np.float32))
        assert buffer.duration > 0
        
        buffer.clear()
        assert buffer.duration == 0.0


class TestAudioDetector:
    """Tests for AudioDetector class."""
    
    def test_init(self):
        """Test detector initialization."""
        detector = AudioDetector(silence_threshold_db=-40.0)
        assert detector.silence_threshold == pytest.approx(0.01, rel=0.1)
        
    def test_detect_silence(self):
        """Test silence detection."""
        detector = AudioDetector(silence_threshold_db=-40.0)
        
        # Very quiet audio
        quiet = np.random.randn(1600).astype(np.float32) * 0.001
        metrics = detector.analyze(quiet)
        
        assert metrics.is_silent == True
        assert metrics.activity_level < 0.1
        
    def test_detect_activity(self):
        """Test activity detection."""
        detector = AudioDetector(silence_threshold_db=-40.0)
        
        # Loud audio
        loud = np.random.randn(1600).astype(np.float32) * 0.2
        metrics = detector.analyze(loud)
        
        assert metrics.is_silent == False
        assert metrics.activity_level > 0.3
        
    def test_detect_spike(self):
        """Test spike detection."""
        detector = AudioDetector(spike_threshold_db=6.0)
        
        # First quiet, then loud
        quiet = np.random.randn(1600).astype(np.float32) * 0.01
        detector.analyze(quiet)
        
        loud = np.random.randn(1600).astype(np.float32) * 0.3
        metrics = detector.analyze(loud)
        
        assert metrics.is_spike == True
        
    def test_empty_audio(self):
        """Test with empty audio."""
        detector = AudioDetector()
        metrics = detector.analyze(np.array([]))
        
        assert metrics.is_silent == True
        assert metrics.rms == 0.0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
