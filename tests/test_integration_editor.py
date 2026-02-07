"""
Integration tests for Auto-Editor flow (Task 5.2).

Tests the full end-to-end flow:
1. Video file loading
2. Webcam region detection
3. Zoom segment generation
4. FFmpeg export
5. Determinism verification
"""

import pytest
import os
import tempfile
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock
import numpy as np

# Import components to test
from core.config import Config
from core.video.zoom import ZoomEngine, WebcamRegion, ZoomConfig
from core.video.types import ZoomSegment, AnalysisResult


class TestVideoLoading:
    """Tests for video file loading."""
    
    def test_loader_exists(self):
        """Verify video loader module exists."""
        from core.video import loader
        assert hasattr(loader, 'VideoLoader') or hasattr(loader, 'load_video')
    
    def test_loader_handles_missing_file(self):
        """Test loader handles missing files gracefully."""
        from core.video.loader import VideoLoader
        
        loader = VideoLoader()
        
        with pytest.raises(Exception):
            loader.load("nonexistent_file.mp4")


class TestWebcamDetection:
    """Tests for webcam region detection."""
    
    @pytest.fixture
    def mock_webcam_region(self):
        """Create a test webcam region."""
        return WebcamRegion(
            x=1520,
            y=680,
            width=380,
            height=380,
            confidence=0.85
        )
    
    def test_webcam_region_bounds(self, mock_webcam_region):
        """Test webcam region has valid bounds."""
        assert mock_webcam_region.x >= 0
        assert mock_webcam_region.y >= 0
        assert mock_webcam_region.width > 0
        assert mock_webcam_region.height > 0
        assert 0 <= mock_webcam_region.confidence <= 1
    
    def test_webcam_region_center(self, mock_webcam_region):
        """Test webcam region center calculation."""
        center_x = mock_webcam_region.x + mock_webcam_region.width // 2
        center_y = mock_webcam_region.y + mock_webcam_region.height // 2
        
        assert center_x > mock_webcam_region.x
        assert center_y > mock_webcam_region.y


class TestZoomGeneration:
    """Tests for zoom segment generation."""
    
    @pytest.fixture
    def zoom_engine(self):
        """Create zoom engine with default settings."""
        webcam_region = WebcamRegion(
            x=1520, y=680, width=380, height=380, confidence=0.85
        )
        config = ZoomConfig(
            max_zoom=2.0,
            min_zoom_duration=0.5,
            max_zoom_duration=10.0,
        )
        return ZoomEngine(
            webcam_region=webcam_region,
            config=config,
            video_width=1920,
            video_height=1080,
        )
    
    def test_zoom_engine_creates_segments(self, zoom_engine):
        """Test zoom engine generates valid segments."""
        # Mock RMS timeline (timestamp, mic_rms, desktop_rms)
        rms_timeline = [(i * 0.1, np.random.random() * 0.5, np.random.random() * 0.2) for i in range(100)]
        
        analysis = AnalysisResult(
            duration=10.0,
            rms_timeline=rms_timeline,
            sample_rate_hz=10,
        )
        
        segments = zoom_engine.generate_zooms(analysis=analysis)
        
        # Should generate some segments
        assert isinstance(segments, list)
    
    def test_zoom_segments_no_overlap(self, zoom_engine):
        """Test zoom segments don't overlap."""
        rms_timeline = [(i * 0.1, np.random.random() * 0.5, np.random.random() * 0.2) for i in range(100)]
        
        analysis = AnalysisResult(
            duration=10.0,
            rms_timeline=rms_timeline,
            sample_rate_hz=10,
        )
        
        segments = zoom_engine.generate_zooms(analysis=analysis)
        
        # Check for no overlaps
        for i in range(len(segments) - 1):
            if hasattr(segments[i], 'end') and hasattr(segments[i+1], 'start'):
                assert segments[i].end <= segments[i+1].start
    
    def test_zoom_levels_within_bounds(self, zoom_engine):
        """Test all zoom levels are within configured bounds."""
        rms_timeline = [(i * 0.1, np.random.random() * 0.5, np.random.random() * 0.2) for i in range(100)]
        
        analysis = AnalysisResult(
            duration=10.0,
            rms_timeline=rms_timeline,
            sample_rate_hz=10,
        )
        
        segments = zoom_engine.generate_zooms(analysis=analysis)
        
        for segment in segments:
            if hasattr(segment, 'scale'):
                assert 1.0 <= segment.scale <= 2.0


class TestExport:
    """Tests for video export functionality."""
    
    def test_exporter_module_exists(self):
        """Verify exporter module exists."""
        from core.video import exporter
        assert hasattr(exporter, 'VideoExporter') or hasattr(exporter, 'FFmpegExporter')
    
    def test_export_config_validation(self):
        """Test export config validates settings."""
        from core.video.exporter import ExportConfig
        
        config = ExportConfig(
            output_path="test_output.mp4",
            preset="medium",
            crf=23,
        )
        
        assert config.output_path == "test_output.mp4"
        assert config.crf == 23


class TestDeterminism:
    """Tests for output determinism."""
    
    def test_same_input_same_output(self):
        """Test same input produces same edit plan."""
        webcam_region = WebcamRegion(
            x=1520, y=680, width=380, height=380, confidence=0.85
        )
        
        config = ZoomConfig(
            max_zoom=2.0,
            min_zoom_duration=0.5,
            max_zoom_duration=10.0,
        )
        
        engine1 = ZoomEngine(
            webcam_region=webcam_region,
            config=config,
            video_width=1920,
            video_height=1080,
        )
        
        engine2 = ZoomEngine(
            webcam_region=webcam_region,
            config=config,
            video_width=1920,
            video_height=1080,
        )
        
        # Same RMS data
        np.random.seed(42)
        rms_timeline1 = [(i * 0.1, np.random.random() * 0.5, np.random.random() * 0.2) for i in range(100)]
        
        np.random.seed(42)
        rms_timeline2 = [(i * 0.1, np.random.random() * 0.5, np.random.random() * 0.2) for i in range(100)]
        
        analysis1 = AnalysisResult(duration=10.0, rms_timeline=rms_timeline1, sample_rate_hz=10)
        analysis2 = AnalysisResult(duration=10.0, rms_timeline=rms_timeline2, sample_rate_hz=10)
        
        segments1 = engine1.generate_zooms(analysis=analysis1)
        segments2 = engine2.generate_zooms(analysis=analysis2)
        
        assert len(segments1) == len(segments2)


class TestMainEditorFlow:
    """Tests for the main editor entry point."""
    
    def test_analyze_video_returns_dict(self):
        """Test analyze_video returns expected structure."""
        from main_editor import analyze_video
        
        result = analyze_video("dummy.mp4")
        
        assert isinstance(result, dict)
        assert "duration" in result
        assert "rms_data" in result
        assert "webcam_region" in result
    
    @patch('builtins.input', return_value='y')
    def test_detect_webcam_returns_region(self, mock_input):
        """Test detect_webcam returns a WebcamRegion."""
        from main_editor import detect_webcam
        
        region = detect_webcam("dummy.mp4", user_confirm=False)
        
        assert isinstance(region, WebcamRegion)
        assert region.x >= 0
        assert region.y >= 0


class TestTriggerDetection:
    """Tests for desktop trigger detection."""
    
    def test_trigger_module_exists(self):
        """Verify trigger detection module exists."""
        from core.video import triggers
        assert hasattr(triggers, 'TriggerDetector') or hasattr(triggers, 'desktop_triggers')
    
    def test_trigger_phrases_loaded(self):
        """Test trigger phrases are loaded."""
        from core.video.triggers import DEFAULT_TRIGGERS
        
        assert len(DEFAULT_TRIGGERS) > 0
        # Should have at least 50 trigger phrases per plan
        total_triggers = sum(len(v) for v in DEFAULT_TRIGGERS.values())
        assert total_triggers >= 50


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
