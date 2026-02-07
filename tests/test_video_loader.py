"""
Tests for video loader module.
"""

import pytest
from pathlib import Path
from unittest.mock import patch, MagicMock
import json

from core.video.loader import VideoLoader, load_video, run_ffprobe
from core.video.types import VideoFile, AudioTrack


class TestRunFFprobe:
    """Tests for ffprobe helper function."""
    
    def test_success(self, tmp_path):
        """Test successful ffprobe execution."""
        mock_output = {
            "format": {"duration": "120.5"},
            "streams": []
        }
        
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(
                returncode=0,
                stdout=json.dumps(mock_output),
                stderr=""
            )
            
            result = run_ffprobe(tmp_path / "test.mp4", "-show_format")
            
            assert result == mock_output
            mock_run.assert_called_once()
    
    def test_ffprobe_not_found(self, tmp_path):
        """Test when ffprobe is not installed."""
        with patch("subprocess.run") as mock_run:
            mock_run.side_effect = FileNotFoundError()
            
            result = run_ffprobe(tmp_path / "test.mp4")
            
            assert result is None
    
    def test_ffprobe_failure(self, tmp_path):
        """Test when ffprobe returns error."""
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(
                returncode=1,
                stdout="",
                stderr="Error reading file"
            )
            
            result = run_ffprobe(tmp_path / "test.mp4")
            
            assert result is None


class TestVideoLoader:
    """Tests for VideoLoader class."""
    
    @pytest.fixture
    def loader(self):
        """Create a VideoLoader instance."""
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0)
            return VideoLoader()
    
    @pytest.fixture
    def mock_probe_data(self):
        """Sample ffprobe output."""
        return {
            "format": {
                "duration": "3600.5",
                "bit_rate": "5000000",
                "format_name": "mov,mp4,m4a,3gp,3g2,mj2",
                "size": "2250000000"
            },
            "streams": [
                {
                    "index": 0,
                    "codec_type": "video",
                    "codec_name": "h264",
                    "width": 1920,
                    "height": 1080,
                    "r_frame_rate": "30/1"
                },
                {
                    "index": 1,
                    "codec_type": "audio",
                    "codec_name": "aac",
                    "channels": 2,
                    "sample_rate": "48000",
                    "bit_rate": "192000",
                    "disposition": {"default": 1},
                    "tags": {"language": "eng", "title": "Main Audio"}
                },
                {
                    "index": 2,
                    "codec_type": "audio",
                    "codec_name": "aac",
                    "channels": 2,
                    "sample_rate": "48000",
                    "disposition": {"default": 0},
                    "tags": {"language": "eng", "title": "Commentary"}
                }
            ]
        }
    
    def test_load_video(self, loader, mock_probe_data, tmp_path):
        """Test loading a video file."""
        video_path = tmp_path / "test.mp4"
        video_path.touch()
        
        with patch("core.video.loader.run_ffprobe") as mock_ffprobe:
            mock_ffprobe.return_value = mock_probe_data
            
            video = loader.load(video_path)
            
            assert isinstance(video, VideoFile)
            assert video.duration == 3600.5
            assert video.width == 1920
            assert video.height == 1080
            assert video.fps == 30.0
            assert video.codec == "h264"
            assert video.container == "mov"
            assert len(video.audio_tracks) == 2
    
    def test_load_video_not_found(self, loader, tmp_path):
        """Test loading non-existent file."""
        with pytest.raises(FileNotFoundError):
            loader.load(tmp_path / "nonexistent.mp4")
    
    def test_load_video_invalid(self, loader, tmp_path):
        """Test loading invalid video file."""
        video_path = tmp_path / "test.mp4"
        video_path.touch()
        
        with patch("core.video.loader.run_ffprobe") as mock_ffprobe:
            mock_ffprobe.return_value = None
            
            with pytest.raises(ValueError):
                loader.load(video_path)
    
    def test_extract_audio_tracks(self, loader, mock_probe_data):
        """Test audio track extraction."""
        tracks = loader._extract_audio_tracks(mock_probe_data["streams"])
        
        assert len(tracks) == 2
        
        # First track
        assert tracks[0].index == 0
        assert tracks[0].codec == "aac"
        assert tracks[0].channels == 2
        assert tracks[0].sample_rate == 48000
        assert tracks[0].title == "Main Audio"
        assert tracks[0].is_default is True
        
        # Second track
        assert tracks[1].index == 1
        assert tracks[1].title == "Commentary"
        assert tracks[1].is_default is False
    
    def test_parse_fps_fraction(self, loader):
        """Test parsing FPS from fraction string."""
        assert loader._parse_fps("30/1") == 30.0
        assert loader._parse_fps("60/1") == 60.0
        assert abs(loader._parse_fps("30000/1001") - 29.97) < 0.01
        assert abs(loader._parse_fps("24000/1001") - 23.976) < 0.01
    
    def test_parse_fps_decimal(self, loader):
        """Test parsing FPS from decimal string."""
        assert loader._parse_fps("29.97") == 29.97
        assert loader._parse_fps("60") == 60.0
    
    def test_validate_valid_video(self, loader, tmp_path):
        """Test validating a valid video."""
        video_path = tmp_path / "test.mp4"
        video_path.touch()
        
        with patch("core.video.loader.run_ffprobe") as mock_ffprobe:
            mock_ffprobe.return_value = {
                "streams": [{"codec_type": "video"}]
            }
            
            assert loader.validate(video_path) is True
    
    def test_validate_no_video_stream(self, loader, tmp_path):
        """Test validating file without video stream."""
        video_path = tmp_path / "audio.mp3"
        video_path.touch()
        
        with patch("core.video.loader.run_ffprobe") as mock_ffprobe:
            mock_ffprobe.return_value = {"streams": []}
            
            assert loader.validate(video_path) is False


class TestVideoFile:
    """Tests for VideoFile dataclass."""
    
    def test_aspect_ratio(self):
        """Test aspect ratio calculation."""
        video = VideoFile(
            path=Path("test.mp4"),
            duration=100,
            width=1920,
            height=1080,
            fps=30.0
        )
        
        assert abs(video.aspect_ratio - 16/9) < 0.01
    
    def test_frame_count(self):
        """Test frame count calculation."""
        video = VideoFile(
            path=Path("test.mp4"),
            duration=60.0,
            width=1920,
            height=1080,
            fps=30.0
        )
        
        assert video.frame_count == 1800
    
    def test_get_audio_track(self):
        """Test getting audio track by index."""
        track = AudioTrack(index=0, stream_index=1)
        video = VideoFile(
            path=Path("test.mp4"),
            duration=100,
            width=1920,
            height=1080,
            fps=30.0,
            audio_tracks=[track]
        )
        
        assert video.get_audio_track(0) == track
        assert video.get_audio_track(1) is None


class TestAudioTrack:
    """Tests for AudioTrack dataclass."""
    
    def test_str_with_title(self):
        """Test string representation with title."""
        track = AudioTrack(
            index=0,
            stream_index=1,
            codec="aac",
            channels=2,
            sample_rate=48000,
            title="Main Audio"
        )
        
        assert "Main Audio" in str(track)
        assert "aac" in str(track)
    
    def test_str_without_title(self):
        """Test string representation without title."""
        track = AudioTrack(index=0, stream_index=1)
        
        assert "Track 0" in str(track)


class TestLoadVideoConvenience:
    """Tests for load_video convenience function."""
    
    def test_load_video_function(self, tmp_path):
        """Test convenience function."""
        video_path = tmp_path / "test.mp4"
        video_path.touch()
        
        mock_probe_data = {
            "format": {"duration": "100"},
            "streams": [
                {
                    "codec_type": "video",
                    "codec_name": "h264",
                    "width": 1920,
                    "height": 1080,
                    "r_frame_rate": "30/1"
                }
            ]
        }
        
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0)
            
            with patch("core.video.loader.run_ffprobe") as mock_ffprobe:
                mock_ffprobe.return_value = mock_probe_data
                
                video = load_video(video_path)
                
                assert isinstance(video, VideoFile)
                assert video.duration == 100.0
