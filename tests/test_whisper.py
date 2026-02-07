"""
Tests for Whisper transcriber.
Integration tests can be skipped in CI if no GPU.
"""

import pytest
from unittest.mock import Mock, patch, MagicMock
import numpy as np

from core.whisper.types import TranscriptSegment, WhisperConfig, WhisperStatus


class TestTranscriptSegment:
    """Tests for TranscriptSegment dataclass."""
    
    def test_creation(self):
        """Test segment creation."""
        segment = TranscriptSegment(
            text="Hello world",
            start_time=0.0,
            end_time=1.5,
            confidence=-0.3,
            source="mic"
        )
        assert segment.text == "Hello world"
        assert segment.duration == 1.5
        
    def test_str_representation(self):
        """Test string representation."""
        segment = TranscriptSegment(
            text="Test",
            start_time=5.0,
            end_time=7.0
        )
        str_repr = str(segment)
        assert "5.0" in str_repr
        assert "7.0" in str_repr
        assert "Test" in str_repr


class TestWhisperConfig:
    """Tests for WhisperConfig dataclass."""
    
    def test_defaults(self):
        """Test default configuration."""
        config = WhisperConfig()
        assert config.model_size == "base"
        assert config.device == "auto"
        assert config.language == "en"
        assert config.vad_filter == True
        
    def test_compute_type_cuda(self):
        """Test compute type for CUDA."""
        config = WhisperConfig(compute_type="auto")
        assert config.get_compute_type("cuda") == "float16"
        
    def test_compute_type_cpu(self):
        """Test compute type for CPU."""
        config = WhisperConfig(compute_type="auto")
        assert config.get_compute_type("cpu") == "int8"
        
    def test_explicit_compute_type(self):
        """Test explicit compute type override."""
        config = WhisperConfig(compute_type="float32")
        assert config.get_compute_type("cuda") == "float32"


class TestWhisperStatus:
    """Tests for WhisperStatus dataclass."""
    
    def test_default_status(self):
        """Test default status."""
        status = WhisperStatus()
        assert status.loaded == False
        assert status.device == "cpu"
        
    def test_to_dict(self):
        """Test dictionary serialization."""
        status = WhisperStatus(
            loaded=True,
            device="cuda",
            model_size="base",
            compute_type="float16",
            gpu_available=True
        )
        d = status.to_dict()
        assert d["loaded"] == True
        assert d["device"] == "cuda"


class TestWhisperTranscriberMocked:
    """Tests for WhisperTranscriber with mocked faster-whisper."""
    
    @patch('core.whisper.streaming.WhisperModel')
    def test_load_with_cuda(self, mock_model_class):
        """Test loading with CUDA available."""
        from core.whisper.streaming import WhisperTranscriber
        
        with patch('torch.cuda.is_available', return_value=True):
            transcriber = WhisperTranscriber(
                config=WhisperConfig(device="auto")
            )
            status = transcriber.load()
            
            assert status.loaded == True
            assert status.device == "cuda"
            assert status.gpu_available == True
            
    @patch('core.whisper.streaming.WhisperModel')
    def test_load_cpu_fallback(self, mock_model_class):
        """Test fallback to CPU when CUDA unavailable."""
        from core.whisper.streaming import WhisperTranscriber
        
        with patch.dict('sys.modules', {'torch': None}):
            transcriber = WhisperTranscriber(
                config=WhisperConfig(device="cuda")
            )
            status = transcriber.load()
            
            # Should fall back to CPU
            assert status.loaded == True
            assert status.device == "cpu"
            
    @patch('core.whisper.streaming.WhisperModel')
    def test_model_size_downgrade_on_cpu(self, mock_model_class):
        """Test that large models are downgraded on CPU."""
        from core.whisper.streaming import WhisperTranscriber
        
        with patch.dict('sys.modules', {'torch': None}):
            transcriber = WhisperTranscriber(
                config=WhisperConfig(model_size="large-v3", device="auto")
            )
            status = transcriber.load()
            
            # Should downgrade to base on CPU
            assert status.model_size == "base"
            
    def test_not_loaded_initially(self):
        """Test transcriber not loaded initially."""
        from core.whisper.streaming import WhisperTranscriber
        
        transcriber = WhisperTranscriber()
        assert transcriber.is_loaded == False
        
    @patch('core.whisper.streaming.WhisperModel')
    def test_transcribe_chunk_without_load(self, mock_model_class):
        """Test transcribe_chunk returns None if not loaded."""
        from core.whisper.streaming import WhisperTranscriber
        
        transcriber = WhisperTranscriber()
        audio = np.random.randn(16000).astype(np.float32)
        
        result = transcriber.transcribe_chunk(audio)
        assert result is None
        
    @patch('core.whisper.streaming.WhisperModel')
    def test_transcribe_chunk_short_audio(self, mock_model_class):
        """Test transcribe_chunk with too short audio."""
        from core.whisper.streaming import WhisperTranscriber
        
        with patch.dict('sys.modules', {'torch': None}):
            transcriber = WhisperTranscriber()
            transcriber.load()
            
            # Less than 100ms
            short_audio = np.random.randn(1000).astype(np.float32)
            result = transcriber.transcribe_chunk(short_audio)
            assert result is None


class TestWhisperTranscriberCallback:
    """Tests for callback functionality."""
    
    @patch('core.whisper.streaming.WhisperModel')
    def test_callback_set(self, mock_model_class):
        """Test setting callback."""
        from core.whisper.streaming import WhisperTranscriber
        
        transcriber = WhisperTranscriber()
        callback = Mock()
        transcriber.set_callback(callback)
        
        assert transcriber._on_transcript == callback


class TestStreamingTranscriberAlias:
    """Test backwards compatible alias."""
    
    def test_alias_exists(self):
        """Test StreamingTranscriber alias."""
        from core.whisper.streaming import StreamingTranscriber, WhisperTranscriber
        assert StreamingTranscriber is WhisperTranscriber


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
