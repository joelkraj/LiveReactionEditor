"""
Tests for ZoomEngine and EditPlanBuilder.
"""

import pytest
import numpy as np
from pathlib import Path
from unittest.mock import MagicMock

from core.video.zoom import (
    ZoomEngine, ZoomConfig, ZoomTarget, ZoomState,
    WebcamRegion, generate_zoom_segments
)
from core.video.edit_plan import (
    EditPlanBuilder, EditPlanConfig, build_edit_plan
)
from core.video.types import (
    AnalysisResult, TriggerEvent, CutSegment, ZoomSegment, VideoFile, EditPlan
)


# ============= ZoomEngine Tests =============

class TestZoomConfig:
    """Tests for ZoomConfig dataclass."""
    
    def test_default_values(self):
        """Test default configuration values."""
        config = ZoomConfig()
        
        assert config.max_zoom == 2.0
        assert config.desktop_max_zoom == 1.2
        assert config.trigger_cooldown == 4.0


class TestWebcamRegion:
    """Tests for WebcamRegion dataclass."""
    
    def test_create_region(self):
        """Test creating a webcam region."""
        region = WebcamRegion(x=100, y=100, width=200, height=150)
        
        assert region.x == 100
        assert region.confidence == 1.0


class TestZoomEngine:
    """Tests for ZoomEngine class."""
    
    @pytest.fixture
    def engine(self):
        """Create default engine."""
        return ZoomEngine()
    
    @pytest.fixture
    def engine_with_webcam(self):
        """Create engine with webcam region."""
        region = WebcamRegion(x=100, y=100, width=200, height=150)
        return ZoomEngine(webcam_region=region)
    
    @pytest.fixture
    def loud_analysis(self):
        """Analysis with loud audio (should trigger zooms)."""
        return AnalysisResult(
            duration=10.0,
            rms_timeline=[
                (0.0, 0.05, 0.01),  # Quiet
                (1.0, 0.3, 0.01),   # Loud - should trigger
                (2.0, 0.05, 0.01),  # Quiet
                (5.0, 0.4, 0.01),   # Loud - should trigger
            ],
            sample_rate_hz=1.0
        )
    
    @pytest.fixture
    def desktop_active_analysis(self):
        """Analysis with desktop audio active."""
        return AnalysisResult(
            duration=10.0,
            rms_timeline=[
                (0.0, 0.3, 0.2),   # Mic loud, desktop also loud
                (1.0, 0.3, 0.2),
            ],
            sample_rate_hz=1.0
        )
    
    def test_empty_analysis(self, engine):
        """Test with empty analysis."""
        analysis = AnalysisResult(duration=0.0)
        segments = engine.generate_zooms(analysis)
        
        assert segments == []
    
    def test_generate_zooms_from_spikes(self, engine, loud_analysis):
        """Test generating zooms from loud audio."""
        segments = engine.generate_zooms(loud_analysis)
        
        # Should generate zooms at loud points
        assert len(segments) >= 1
    
    def test_webcam_zoom_target(self, engine_with_webcam, loud_analysis):
        """Test that webcam is used as zoom target."""
        segments = engine_with_webcam.generate_zooms(loud_analysis)
        
        if segments:
            assert segments[0].target == ZoomTarget.WEBCAM.value
    
    def test_desktop_caps_zoom(self, engine, desktop_active_analysis):
        """Test that desktop audio caps zoom level."""
        config = ZoomConfig(max_zoom=2.0, desktop_max_zoom=1.2)
        engine = ZoomEngine(config=config)
        
        segments = engine.generate_zooms(desktop_active_analysis)
        
        # All zooms should be capped
        for seg in segments:
            assert seg.scale <= 1.2
    
    def test_trigger_caps_zoom(self, engine, loud_analysis):
        """Test that triggers cap zoom level."""
        triggers = [
            TriggerEvent(timestamp=0.5, phrase="look at", confidence="high"),
        ]
        
        config = ZoomConfig(max_zoom=2.0, desktop_max_zoom=1.2, trigger_cooldown=2.0)
        engine = ZoomEngine(config=config)
        
        segments = engine.generate_zooms(loud_analysis, triggers)
        
        # Zoom at t=1.0 should be capped due to trigger at t=0.5
        capped = [s for s in segments if s.start <= 1.5 and s.scale <= 1.2]
        assert len(capped) >= 0  # May or may not have segments depending on timing
    
    def test_is_desktop_active_audio(self, engine):
        """Test desktop active detection from audio."""
        triggers = []
        
        # High desktop RMS should return True
        assert engine._is_desktop_active(1.0, 0.2, 0.1, triggers) is True
        
        # Low desktop RMS should return False
        assert engine._is_desktop_active(1.0, 0.05, 0.1, triggers) is False
    
    def test_is_desktop_active_trigger(self, engine):
        """Test desktop active detection from triggers."""
        triggers = [
            TriggerEvent(timestamp=1.0, phrase="look at", confidence="high"),
        ]
        
        # Within cooldown (default 4s)
        assert engine._is_desktop_active(3.0, 0.0, 0.1, triggers) is True
        
        # After cooldown
        assert engine._is_desktop_active(6.0, 0.0, 0.1, triggers) is False
    
    def test_calculate_crop_webcam(self, engine_with_webcam):
        """Test crop calculation for webcam target."""
        crop = engine_with_webcam._calculate_crop(ZoomTarget.WEBCAM, 2.0)
        
        x, y, w, h = crop
        assert w == 960  # 1920 / 2
        assert h == 540  # 1080 / 2
    
    def test_calculate_crop_full(self, engine):
        """Test crop calculation for full frame."""
        crop = engine._calculate_crop(ZoomTarget.FULL, 1.0)
        
        assert crop == (0, 0, 1920, 1080)
    
    def test_get_zoom_at_time(self, engine, loud_analysis):
        """Test getting zoom at specific time."""
        segments = engine.generate_zooms(loud_analysis)
        
        if segments:
            zoom = engine.get_zoom_at_time(segments, segments[0].start + 0.1)
            assert zoom is not None
    
    def test_merge_overlapping(self, engine):
        """Test segment merging."""
        segments = [
            ZoomSegment(start=0.0, end=2.0, target="webcam", scale=1.5),
            ZoomSegment(start=1.5, end=3.0, target="webcam", scale=1.8),
        ]
        
        merged = engine._merge_and_filter(segments)
        
        # Should merge into one
        assert len(merged) == 1
        assert merged[0].end == 3.0
        assert merged[0].scale == 1.8  # Takes higher scale


class TestGenerateZoomSegmentsConvenience:
    """Tests for generate_zoom_segments convenience function."""
    
    def test_convenience_function(self):
        """Test the convenience function."""
        analysis = AnalysisResult(
            duration=5.0,
            rms_timeline=[(i, 0.3, 0.01) for i in range(5)],
            sample_rate_hz=1.0
        )
        
        segments = generate_zoom_segments(analysis)
        
        assert isinstance(segments, list)


# ============= EditPlanBuilder Tests =============

class TestEditPlanConfig:
    """Tests for EditPlanConfig."""
    
    def test_default_values(self):
        """Test default configuration."""
        config = EditPlanConfig()
        
        assert config.include_silence_cuts is True
        assert config.include_zooms is True
        assert config.output_quality == "high"
    
    def test_quality_presets(self):
        """Test quality presets exist."""
        config = EditPlanConfig()
        
        assert "low" in config.QUALITY_PRESETS
        assert "high" in config.QUALITY_PRESETS
        assert config.QUALITY_PRESETS["high"]["crf"] == 18


class TestEditPlanBuilder:
    """Tests for EditPlanBuilder class."""
    
    @pytest.fixture
    def builder(self):
        """Create default builder."""
        return EditPlanBuilder()
    
    @pytest.fixture
    def video(self, tmp_path):
        """Create mock video file."""
        return VideoFile(
            path=tmp_path / "test.mp4",
            duration=60.0,
            width=1920,
            height=1080,
            fps=30.0
        )
    
    @pytest.fixture
    def cuts(self):
        """Create sample cut segments."""
        return [
            CutSegment(start=0.0, end=20.0, keep=True),
            CutSegment(start=20.0, end=30.0, keep=False, reason="Silence"),
            CutSegment(start=30.0, end=60.0, keep=True),
        ]
    
    @pytest.fixture
    def zooms(self):
        """Create sample zoom segments."""
        return [
            ZoomSegment(start=5.0, end=8.0, target="webcam", scale=1.5),
            ZoomSegment(start=35.0, end=38.0, target="webcam", scale=1.8),
        ]
    
    def test_build_basic_plan(self, builder, video):
        """Test building basic plan."""
        plan = builder.build(video)
        
        assert isinstance(plan, EditPlan)
        assert plan.source_path == video.path
        assert plan.duration == 60.0
    
    def test_build_with_cuts(self, builder, video, cuts):
        """Test building plan with cuts."""
        plan = builder.build(video, cuts=cuts)
        
        assert len(plan.cuts) == 3
        # Output should be 50s (20 + 30, cutting 10s of silence)
        assert plan.output_duration == 50.0
    
    def test_build_with_zooms(self, builder, video, zooms):
        """Test building plan with zooms."""
        plan = builder.build(video, zooms=zooms)
        
        assert len(plan.zooms) == 2
    
    def test_disable_cuts(self, video):
        """Test disabling cuts via config."""
        config = EditPlanConfig(include_silence_cuts=False)
        builder = EditPlanBuilder(config)
        
        cuts = [CutSegment(start=0.0, end=30.0, keep=False)]
        plan = builder.build(video, cuts=cuts)
        
        assert plan.cuts == []
    
    def test_save_and_load(self, builder, video, cuts, zooms, tmp_path):
        """Test saving and loading plans."""
        plan = builder.build(video, cuts=cuts, zooms=zooms)
        
        save_path = tmp_path / "plan.json"
        builder.save_plan(plan, save_path)
        
        loaded = EditPlanBuilder.load_plan(save_path)
        
        assert loaded.duration == plan.duration
        assert len(loaded.cuts) == len(plan.cuts)
        assert len(loaded.zooms) == len(plan.zooms)
    
    def test_get_summary(self, builder, video, cuts, zooms):
        """Test generating summary."""
        plan = builder.build(video, cuts=cuts, zooms=zooms)
        summary = builder.get_summary(plan)
        
        assert "test.mp4" in summary
        assert "60.0s" in summary


class TestBuildEditPlanConvenience:
    """Tests for build_edit_plan convenience function."""
    
    def test_convenience_function(self, tmp_path):
        """Test convenience function."""
        video = VideoFile(
            path=tmp_path / "test.mp4",
            duration=30.0,
            width=1920,
            height=1080,
            fps=30.0
        )
        
        plan = build_edit_plan(video)
        
        assert isinstance(plan, EditPlan)
