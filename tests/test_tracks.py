"""
Tests for audio track extraction module.
"""

import pytest
from pathlib import Path
from unittest.mock import patch, MagicMock
import numpy as np
import tempfile
import wave
import struct

from core.audio.tracks import (
    extract_audio_track,
    AudioTrackExtractor,
    _read_wav_float32,
)


@pytest.fixture
def mock_wav_file():
    """Create a temporary WAV file for testing."""
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
        tmp_path = Path(f.name)
    
    # Create a simple WAV file
    sample_rate = 16000
    duration = 1.0  # 1 second
    samples = int(sample_rate * duration)
    
    # Generate sine wave
    t = np.linspace(0, duration, samples, dtype=np.float32)
    audio = (0.5 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
    
    with wave.open(str(tmp_path), 'wb') as wav:
        wav.setnchannels(1)
        wav.setsampwidth(4)  # 32-bit float
        wav.setframerate(sample_rate)
        wav.writeframes(audio.tobytes())
    
    yield tmp_path
    
    if tmp_path.exists():
        tmp_path.unlink()


class TestReadWavFloat32:
    """Tests for WAV file reading."""
    
    def test_read_float32_wav(self, mock_wav_file):
        """Test reading a float32 WAV file."""
        audio = _read_wav_float32(mock_wav_file)
        
        assert isinstance(audio, np.ndarray)
        assert audio.dtype == np.float32
        assert len(audio) == 16000  # 1 second at 16kHz
    
    def test_read_stereo_wav(self):
        """Test reading stereo WAV and converting to mono."""
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            tmp_path = Path(f.name)
        
        try:
            # Create stereo WAV
            sample_rate = 16000
            samples = 1600
            
            # Stereo data (interleaved)
            left = np.ones(samples, dtype=np.float32) * 0.5
            right = np.ones(samples, dtype=np.float32) * -0.5
            stereo = np.column_stack([left, right]).flatten()
            
            with wave.open(str(tmp_path), 'wb') as wav:
                wav.setnchannels(2)
                wav.setsampwidth(4)
                wav.setframerate(sample_rate)
                wav.writeframes(stereo.astype(np.float32).tobytes())
            
            audio = _read_wav_float32(tmp_path)
            
            assert len(audio) == samples
            # Average of 0.5 and -0.5 should be close to 0
            assert np.allclose(audio, 0, atol=0.01)
            
        finally:
            if tmp_path.exists():
                tmp_path.unlink()


class TestExtractAudioTrack:
    """Tests for extract_audio_track function."""
    
    def test_file_not_found(self):
        """Test with non-existent file."""
        with pytest.raises(FileNotFoundError):
            extract_audio_track("/nonexistent/path.mp4")
    
    def test_successful_extraction(self, tmp_path):
        """Test that command is built correctly (mocked FFmpeg)."""
        video_path = tmp_path / "test.mp4"
        video_path.touch()
        
        with patch("subprocess.run") as mock_run:
            # FFmpeg will fail because no real video, but we can check the command
            mock_run.return_value = MagicMock(
                returncode=1,
                stderr="No such file or directory"
            )
            
            # This will fail, but we're testing command construction
            try:
                extract_audio_track(video_path, track_index=0)
            except ValueError:
                pass  # Expected
            
            # Verify FFmpeg was called with correct arguments
            assert mock_run.called
            call_args = mock_run.call_args[0][0]
            assert "ffmpeg" in call_args
            assert "-map" in call_args
            assert "0:a:0" in call_args
    
    def test_invalid_track_index(self, tmp_path):
        """Test with invalid track index."""
        video_path = tmp_path / "test.mp4"
        video_path.touch()
        
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(
                returncode=1,
                stderr="Stream map '0:a:5' does not match any streams"
            )
            
            with pytest.raises(ValueError, match="does not exist"):
                extract_audio_track(video_path, track_index=5)


class TestAudioTrackExtractor:
    """Tests for AudioTrackExtractor class."""
    
    @pytest.fixture
    def extractor(self):
        """Create extractor with mocked FFmpeg check."""
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0)
            return AudioTrackExtractor(sample_rate=16000, mono=True)
    
    def test_init(self, extractor):
        """Test extractor initialization."""
        assert extractor.sample_rate == 16000
        assert extractor.mono is True
    
    def test_get_duration(self, extractor, tmp_path):
        """Test getting video duration."""
        video_path = tmp_path / "test.mp4"
        video_path.touch()
        
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(
                returncode=0,
                stdout="3600.5\n"
            )
            
            duration = extractor.get_duration(video_path)
            
            assert duration == 3600.5
    
    def test_get_duration_failure(self, extractor, tmp_path):
        """Test getting duration when ffprobe fails."""
        video_path = tmp_path / "test.mp4"
        video_path.touch()
        
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(
                returncode=1,
                stdout=""
            )
            
            duration = extractor.get_duration(video_path)
            
            assert duration == 0.0
    
    def test_extract_file_not_found(self, extractor):
        """Test extracting from non-existent file."""
        with pytest.raises(FileNotFoundError):
            extractor.extract("/nonexistent/video.mp4")
    
    def test_extract_with_time_params(self, extractor, tmp_path):
        """Test that time parameters are included in command."""
        video_path = tmp_path / "test.mp4"
        video_path.touch()
        
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=1, stderr="test error")
            
            try:
                extractor.extract(video_path, start_time=10.0, duration=60.0)
            except ValueError:
                pass  # Expected
            
            # Check that the command included time parameters
            call_args = mock_run.call_args[0][0]
            assert "-ss" in call_args
            assert "10.0" in call_args
            assert "-t" in call_args
            assert "60.0" in call_args


class TestIntegration:
    """Integration tests (require actual FFmpeg)."""
    
    @pytest.mark.skip(reason="Requires FFmpeg and test video file")
    def test_real_extraction(self):
        """Test real extraction with FFmpeg."""
        # This test requires an actual video file
        video_path = Path("test_video.mp4")
        if not video_path.exists():
            pytest.skip("Test video not found")
        
        audio = extract_audio_track(video_path, track_index=0)
        
        assert isinstance(audio, np.ndarray)
        assert audio.dtype == np.float32
        assert len(audio) > 0
