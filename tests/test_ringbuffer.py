"""
Tests for ring buffer with thread safety and timestamp tracking.
"""

import pytest
import threading
import numpy as np

from core.audio.ringbuffer import RingBuffer, BufferChunk


class TestRingBufferBasic:
    """Basic ring buffer tests."""
    
    def test_init(self):
        """Test buffer initialization."""
        buffer = RingBuffer(duration_seconds=10.0, sample_rate=16000)
        assert buffer.max_samples == 160000
        assert buffer.duration == 0.0
        assert buffer.sample_count == 0
        
    def test_push_and_get_all(self):
        """Test pushing and retrieving all audio."""
        buffer = RingBuffer(duration_seconds=5.0, sample_rate=16000)
        
        # Push 1 second of audio
        audio = np.random.randn(16000).astype(np.float32)
        buffer.push(audio, timestamp=0.0)
        
        assert buffer.duration == pytest.approx(1.0)
        
        result = buffer.get_all()
        assert len(result.samples) == 16000
        np.testing.assert_array_almost_equal(result.samples, audio)
        
    def test_push_with_wrap_around(self):
        """Test buffer wrapping."""
        buffer = RingBuffer(duration_seconds=1.0, sample_rate=16000)
        
        # Push 2 seconds (will wrap)
        audio1 = np.ones(16000, dtype=np.float32) * 1.0
        audio2 = np.ones(16000, dtype=np.float32) * 2.0
        
        buffer.push(audio1, timestamp=0.0)
        buffer.push(audio2, timestamp=1.0)
        
        # Should only have the second audio
        result = buffer.get_all()
        assert len(result.samples) == 16000
        np.testing.assert_array_almost_equal(result.samples, audio2)
        
    def test_get_last(self):
        """Test getting last N seconds."""
        buffer = RingBuffer(duration_seconds=10.0, sample_rate=16000)
        
        # Push 3 seconds
        audio = np.random.randn(48000).astype(np.float32)
        buffer.push(audio, timestamp=0.0)
        
        # Get last 1 second
        result = buffer.get_last(duration_sec=1.0)
        assert len(result.samples) == 16000
        np.testing.assert_array_almost_equal(result.samples, audio[-16000:])


class TestTimestampTracking:
    """Tests for timestamp functionality."""
    
    def test_timestamp_tracking(self):
        """Test that timestamps are tracked correctly."""
        buffer = RingBuffer(duration_seconds=10.0, sample_rate=16000)
        
        # Push audio at timestamp 5.0
        audio = np.random.randn(16000).astype(np.float32)
        buffer.push(audio, timestamp=5.0)
        
        # Check timestamp range
        start, end = buffer.timestamp_range
        assert start == pytest.approx(5.0, abs=0.001)
        # End should be ~5.999 (last sample)
        assert end == pytest.approx(5.0 + (15999 / 16000), abs=0.001)
        
    def test_chunk_timestamps(self):
        """Test that BufferChunk has correct timestamps."""
        buffer = RingBuffer(duration_seconds=10.0, sample_rate=16000)
        
        audio = np.random.randn(16000).astype(np.float32)
        buffer.push(audio, timestamp=10.0)
        
        chunk = buffer.get_last(duration_sec=1.0)
        assert chunk.start_time == pytest.approx(10.0, abs=0.001)


class TestOverlapSupport:
    """Tests for Whisper chunking overlap."""
    
    def test_get_with_overlap(self):
        """Test getting audio with overlap."""
        buffer = RingBuffer(duration_seconds=10.0, sample_rate=16000)
        
        # Push 5 seconds
        audio = np.random.randn(80000).astype(np.float32)
        buffer.push(audio, timestamp=0.0)
        
        # Get 3 seconds with 0.5 second overlap
        chunk, overlap_samples = buffer.get_with_overlap(
            duration_sec=3.0,
            overlap_sec=0.5
        )
        
        expected_total = int(3.5 * 16000)
        assert len(chunk.samples) == expected_total
        assert overlap_samples == 8000  # 0.5 * 16000


class TestThreadSafety:
    """Tests for thread-safe access."""
    
    def test_concurrent_writes(self):
        """Test concurrent writes don't corrupt buffer."""
        buffer = RingBuffer(duration_seconds=5.0, sample_rate=16000)
        errors = []
        
        def writer(thread_id):
            try:
                for i in range(100):
                    audio = np.ones(160, dtype=np.float32) * thread_id
                    buffer.push(audio)
            except Exception as e:
                errors.append(e)
        
        threads = [threading.Thread(target=writer, args=(i,)) for i in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
            
        assert len(errors) == 0
        assert buffer.sample_count > 0
        
    def test_concurrent_read_write(self):
        """Test concurrent reads and writes."""
        buffer = RingBuffer(duration_seconds=5.0, sample_rate=16000)
        errors = []
        
        def writer():
            try:
                for i in range(100):
                    audio = np.random.randn(160).astype(np.float32)
                    buffer.push(audio)
            except Exception as e:
                errors.append(e)
                
        def reader():
            try:
                for i in range(100):
                    buffer.get_last(0.1)
            except Exception as e:
                errors.append(e)
        
        threads = [threading.Thread(target=writer) for _ in range(3)]
        threads += [threading.Thread(target=reader) for _ in range(3)]
        
        for t in threads:
            t.start()
        for t in threads:
            t.join()
            
        assert len(errors) == 0


class TestBackwardsCompatibility:
    """Tests for backwards compatible methods."""
    
    def test_write_alias(self):
        """Test write() alias for push()."""
        buffer = RingBuffer(duration_seconds=5.0, sample_rate=16000)
        audio = np.random.randn(16000).astype(np.float32)
        buffer.write(audio)
        assert buffer.duration == pytest.approx(1.0)
        
    def test_read_alias(self):
        """Test read() alias for get_last()."""
        buffer = RingBuffer(duration_seconds=5.0, sample_rate=16000)
        audio = np.random.randn(16000).astype(np.float32)
        buffer.push(audio)
        
        result = buffer.read(duration=1.0)
        assert len(result) == 16000


class TestClear:
    """Tests for buffer clearing."""
    
    def test_clear(self):
        """Test buffer clearing."""
        buffer = RingBuffer(duration_seconds=5.0, sample_rate=16000)
        
        buffer.push(np.random.randn(16000).astype(np.float32))
        assert buffer.duration > 0
        
        buffer.clear()
        assert buffer.duration == 0.0
        assert buffer.sample_count == 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
