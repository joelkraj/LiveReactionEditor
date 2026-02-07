"""
Tests for audio pipeline integration.
"""

import pytest
from unittest.mock import Mock, patch, MagicMock, AsyncMock
import numpy as np
import asyncio

from core.audio.pipeline import AudioPipeline, PipelineConfig
from core.audio.types import AudioChunk, AudioState
from core.whisper.types import TranscriptSegment


class TestPipelineConfig:
    """Tests for PipelineConfig dataclass."""
    
    def test_defaults(self):
        """Test default configuration."""
        config = PipelineConfig()
        assert config.sample_rate == 16000
        assert config.buffer_duration_sec == 30.0
        assert config.whisper_model == "base"
        
    def test_custom_config(self):
        """Test custom configuration."""
        config = PipelineConfig(
            mic_device="Test Mic",
            sample_rate=44100,
            whisper_model="small"
        )
        assert config.mic_device == "Test Mic"
        assert config.sample_rate == 44100


class TestAudioPipelineInit:
    """Tests for AudioPipeline initialization."""
    
    def test_init_default(self):
        """Test pipeline initialization with defaults."""
        pipeline = AudioPipeline()
        assert pipeline.config is not None
        assert pipeline.is_running == False
        
    def test_init_custom_config(self):
        """Test pipeline initialization with custom config."""
        config = PipelineConfig(sample_rate=44100)
        pipeline = AudioPipeline(config=config)
        assert pipeline.config.sample_rate == 44100


class TestPipelineCallbacks:
    """Tests for pipeline callback functionality."""
    
    def test_callback_registration(self):
        """Test callback registration."""
        pipeline = AudioPipeline()
        
        transcript_cb = Mock()
        state_cb = Mock()
        
        pipeline.on_transcript = transcript_cb
        pipeline.on_state_change = state_cb
        
        assert pipeline.on_transcript == transcript_cb
        assert pipeline.on_state_change == state_cb


class TestPipelineStatus:
    """Tests for pipeline status reporting."""
    
    def test_status_not_running(self):
        """Test status when not running."""
        pipeline = AudioPipeline()
        status = pipeline.get_status()
        
        assert status["running"] == False
        assert status["capture"] is None


class TestPipelineStartStop:
    """Tests for pipeline start/stop with mocked components."""
    
    @patch('core.audio.pipeline.AudioCapture')
    @patch('core.audio.pipeline.WhisperTranscriber')
    @patch('core.audio.pipeline.RingBuffer')
    @patch('core.audio.pipeline.AudioDetector')
    @pytest.mark.asyncio
    async def test_start(self, mock_detector, mock_buffer, mock_transcriber, mock_capture):
        """Test pipeline start."""
        # Setup mocks
        mock_capture_instance = MagicMock()
        mock_capture.return_value = mock_capture_instance
        
        mock_transcriber_instance = MagicMock()
        mock_transcriber_instance.load.return_value = MagicMock(loaded=True)
        mock_transcriber_instance.status = MagicMock()
        mock_transcriber_instance.status.to_dict.return_value = {"loaded": True}
        mock_transcriber.return_value = mock_transcriber_instance
        
        pipeline = AudioPipeline()
        await pipeline.start()
        
        assert pipeline.is_running == True
        mock_capture_instance.start.assert_called_once()
        
    @patch('core.audio.pipeline.AudioCapture')
    @patch('core.audio.pipeline.WhisperTranscriber')
    @patch('core.audio.pipeline.RingBuffer')
    @patch('core.audio.pipeline.AudioDetector')
    @pytest.mark.asyncio
    async def test_stop(self, mock_detector, mock_buffer, mock_transcriber, mock_capture):
        """Test pipeline stop."""
        mock_capture_instance = MagicMock()
        mock_capture.return_value = mock_capture_instance
        
        mock_transcriber_instance = MagicMock()
        mock_transcriber_instance.load.return_value = MagicMock(loaded=True)
        mock_transcriber_instance.status = MagicMock()
        mock_transcriber_instance.status.to_dict.return_value = {"loaded": True}
        mock_transcriber.return_value = mock_transcriber_instance
        
        pipeline = AudioPipeline()
        await pipeline.start()
        await pipeline.stop()
        
        assert pipeline.is_running == False
        mock_capture_instance.stop.assert_called_once()


class TestAudioChunkProcessing:
    """Tests for audio chunk processing."""
    
    def test_on_audio_chunk_handler(self):
        """Test the internal audio chunk handler."""
        pipeline = AudioPipeline()
        
        # Create components manually for testing
        pipeline._mic_buffer = MagicMock()
        pipeline._mic_detector = MagicMock()
        pipeline._mic_detector.analyze.return_value = AudioState(
            rms=0.1, db=-20, is_active=True, is_spike=False, intensity="medium"
        )
        pipeline._mic_transcriber = MagicMock()
        pipeline._mic_transcriber.is_loaded = False
        
        state_cb = Mock()
        pipeline.on_state_change = state_cb
        
        chunk = AudioChunk(
            samples=np.random.randn(1600).astype(np.float32),
            sample_rate=16000,
            timestamp=0.0,
            source="mic"
        )
        
        pipeline._on_audio_chunk(chunk)
        
        # Verify buffer push was called
        pipeline._mic_buffer.push.assert_called_once()
        
        # Verify state change callback was called
        state_cb.assert_called_once()


class TestGetRecentAudio:
    """Tests for getting recent audio."""
    
    def test_get_recent_audio_mic(self):
        """Test getting recent mic audio."""
        pipeline = AudioPipeline()
        pipeline._mic_buffer = MagicMock()
        pipeline._mic_buffer.get_last.return_value = MagicMock(samples=np.zeros(16000))
        
        result = pipeline.get_recent_audio("mic", duration_sec=1.0)
        
        pipeline._mic_buffer.get_last.assert_called_with(1.0)
        assert result is not None
        
    def test_get_recent_audio_no_buffer(self):
        """Test getting audio when buffer not initialized."""
        pipeline = AudioPipeline()
        result = pipeline.get_recent_audio("mic")
        assert result is None


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
