"""
Tests for offline audio analyzer module.
"""

import pytest
import numpy as np

from core.video.analyzer import OfflineAnalyzer, analyze_audio_tracks, TimelinePoint
from core.video.types import AnalysisResult


class TestOfflineAnalyzer:
    """Tests for OfflineAnalyzer class."""
    
    @pytest.fixture
    def analyzer(self):
        """Create default analyzer."""
        return OfflineAnalyzer(sample_rate_hz=10.0)
    
    @pytest.fixture
    def silent_audio(self):
        """1 second of silence at 16kHz."""
        return np.zeros(16000, dtype=np.float32)
    
    @pytest.fixture
    def loud_audio(self):
        """1 second of loud sine wave at 16kHz."""
        t = np.linspace(0, 1, 16000, dtype=np.float32)
        return 0.8 * np.sin(2 * np.pi * 440 * t).astype(np.float32)
    
    @pytest.fixture
    def mixed_audio(self):
        """2 seconds: 1s silence + 1s loud."""
        silence = np.zeros(16000, dtype=np.float32)
        t = np.linspace(0, 1, 16000, dtype=np.float32)
        loud = 0.8 * np.sin(2 * np.pi * 440 * t).astype(np.float32)
        return np.concatenate([silence, loud])
    
    def test_init(self, analyzer):
        """Test analyzer initialization."""
        assert analyzer.sample_rate_hz == 10.0
        assert analyzer.silence_threshold_db == -40.0
    
    def test_analyze_empty_audio(self, analyzer):
        """Test analyzing empty audio."""
        result = analyzer.analyze(np.array([], dtype=np.float32))
        
        assert isinstance(result, AnalysisResult)
        assert result.duration == 0.0
    
    def test_analyze_silent_audio(self, analyzer, silent_audio):
        """Test analyzing silent audio."""
        result = analyzer.analyze(silent_audio, audio_sample_rate=16000)
        
        assert result.duration == 1.0
        assert len(result.rms_timeline) == 10  # 10 Hz for 1 second
        assert len(result.silence_intervals) == 1  # One continuous silence
        assert result.silence_intervals[0][0] == 0.0
        assert len(result.spike_timestamps) == 0  # No spikes in silence
    
    def test_analyze_loud_audio(self, analyzer, loud_audio):
        """Test analyzing loud audio."""
        result = analyzer.analyze(loud_audio, audio_sample_rate=16000)
        
        assert result.duration == 1.0
        assert len(result.rms_timeline) == 10
        assert len(result.silence_intervals) == 0  # No silence
        
        # All RMS values should be significant
        for _, mic_rms, _ in result.rms_timeline:
            assert mic_rms > 0.3
    
    def test_analyze_mixed_audio(self, analyzer, mixed_audio):
        """Test analyzing mixed audio (silence + loud)."""
        result = analyzer.analyze(mixed_audio, audio_sample_rate=16000)
        
        assert result.duration == 2.0
        assert len(result.rms_timeline) == 20  # 10 Hz for 2 seconds
        
        # Should have silence at beginning
        assert len(result.silence_intervals) == 1
        assert result.silence_intervals[0][0] == 0.0
        assert result.silence_intervals[0][1] < 2.0  # Ends before audio ends
    
    def test_analyze_with_desktop_audio(self, analyzer, silent_audio, loud_audio):
        """Test analyzing with separate desktop audio."""
        result = analyzer.analyze(
            silent_audio,  # Silent mic
            loud_audio,    # Loud desktop
            audio_sample_rate=16000
        )
        
        assert result.duration == 1.0
        assert len(result.silence_intervals) == 0  # Desktop is loud
        
        # Check both channels in timeline
        for _, mic_rms, desktop_rms in result.rms_timeline:
            assert mic_rms < 0.01  # Mic is silent
            assert desktop_rms > 0.3  # Desktop is loud
    
    def test_spike_detection(self, analyzer):
        """Test that spikes are detected."""
        # Create audio with sudden volume increase
        silence = np.zeros(8000, dtype=np.float32)  # 0.5s silence
        t = np.linspace(0, 0.5, 8000, dtype=np.float32)
        loud = 0.9 * np.sin(2 * np.pi * 440 * t).astype(np.float32)
        audio = np.concatenate([silence, loud])
        
        result = analyzer.analyze(audio, audio_sample_rate=16000)
        
        # Should detect at least one spike at transition
        assert len(result.spike_timestamps) >= 1
    
    def test_activity_changes(self, analyzer, mixed_audio):
        """Test activity state change detection."""
        result = analyzer.analyze(mixed_audio, audio_sample_rate=16000)
        
        # Should have at least one activity change
        assert len(result.activity_changes) >= 1
    
    def test_get_activity_at_time(self, analyzer, mixed_audio):
        """Test querying activity at specific time."""
        result = analyzer.analyze(mixed_audio, audio_sample_rate=16000)
        
        # Beginning should be silent
        mic_rms, _ = analyzer.get_activity_at_time(result, 0.1)
        assert mic_rms < 0.01
        
        # End should be loud
        mic_rms, _ = analyzer.get_activity_at_time(result, 1.5)
        assert mic_rms > 0.3
    
    def test_is_silence_at_time(self, analyzer, mixed_audio):
        """Test querying silence at specific time."""
        result = analyzer.analyze(mixed_audio, audio_sample_rate=16000)
        
        # Beginning should be silence
        assert analyzer.is_silence_at_time(result, 0.1) is True
        
        # End should not be silence
        assert analyzer.is_silence_at_time(result, 1.9) is False


class TestAnalyzeAudioTracksConvenience:
    """Tests for convenience function."""
    
    def test_convenience_function(self):
        """Test the convenience function."""
        t = np.linspace(0, 1, 16000, dtype=np.float32)
        audio = 0.5 * np.sin(2 * np.pi * 440 * t).astype(np.float32)
        
        result = analyze_audio_tracks(audio, audio_sample_rate=16000)
        
        assert isinstance(result, AnalysisResult)
        assert result.duration == 1.0
        assert len(result.rms_timeline) == 10


class TestAnalysisResult:
    """Tests for AnalysisResult dataclass."""
    
    def test_default_values(self):
        """Test default values."""
        result = AnalysisResult(duration=10.0)
        
        assert result.duration == 10.0
        assert result.rms_timeline == []
        assert result.silence_intervals == []
        assert result.spike_timestamps == []
        assert result.activity_changes == []
        assert result.sample_rate_hz == 10.0
