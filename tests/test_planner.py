"""
Tests for CutPlanner and TriggerDetector.
"""

import pytest
import numpy as np

from core.video.planner import CutPlanner, CutPlannerConfig, plan_cuts
from core.video.triggers import TriggerDetector, TriggerConfig, detect_triggers
from core.video.types import AnalysisResult, CutSegment, TriggerEvent


# ============= CutPlanner Tests =============

class TestCutPlanner:
    """Tests for CutPlanner class."""
    
    @pytest.fixture
    def planner(self):
        """Create default planner."""
        return CutPlanner()
    
    @pytest.fixture
    def analysis_with_silence(self):
        """Analysis with one silence interval."""
        return AnalysisResult(
            duration=60.0,
            silence_intervals=[(20.0, 30.0)],  # 10s silence in middle
            rms_timeline=[(i, 0.3, 0.3) for i in range(60)],
        )
    
    @pytest.fixture
    def analysis_no_silence(self):
        """Analysis with no silence."""
        return AnalysisResult(
            duration=60.0,
            silence_intervals=[],
            rms_timeline=[(i, 0.3, 0.3) for i in range(60)],
        )
    
    def test_plan_empty_analysis(self, planner):
        """Test planning with empty analysis."""
        analysis = AnalysisResult(duration=0.0)
        segments = planner.plan(analysis)
        
        assert segments == []
    
    def test_plan_no_silence(self, planner, analysis_no_silence):
        """Test planning with no silence."""
        segments = planner.plan(analysis_no_silence)
        
        assert len(segments) == 1
        assert segments[0].keep is True
        assert segments[0].start == 0.0
        assert segments[0].end == 60.0
    
    def test_plan_with_silence(self, planner, analysis_with_silence):
        """Test planning with silence interval."""
        segments = planner.plan(analysis_with_silence)
        
        # Should have multiple segments
        assert len(segments) >= 2
        
        # Check that some segments are cut
        cut_segments = [s for s in segments if not s.keep]
        assert len(cut_segments) >= 1
    
    def test_short_silence_not_cut(self, planner):
        """Test that silence shorter than min_duration is not cut."""
        analysis = AnalysisResult(
            duration=60.0,
            silence_intervals=[(20.0, 20.5)],  # 0.5s silence
        )
        
        segments = planner.plan(analysis)
        
        # Should be one kept segment (short silence ignored)
        assert len(segments) == 1
        assert segments[0].keep is True
    
    def test_speech_padding(self):
        """Test that speech padding is applied."""
        config = CutPlannerConfig(
            speech_padding_before=0.5,
            speech_padding_after=0.5,
        )
        planner = CutPlanner(config)
        
        analysis = AnalysisResult(
            duration=60.0,
            silence_intervals=[(20.0, 40.0)],  # 20s silence
        )
        
        segments = planner.plan(analysis)
        
        # Cut segment should exclude padding
        cut_segments = [s for s in segments if not s.keep]
        if cut_segments:
            # Cut should start after padding
            assert cut_segments[0].start >= 20.5
            # Cut should end before padding
            assert cut_segments[0].end <= 39.5
    
    def test_max_cut_ratio(self):
        """Test that max cut ratio is enforced."""
        config = CutPlannerConfig(max_cut_ratio=0.3)
        planner = CutPlanner(config)
        
        # Analysis with lots of silence (would cut > 30%)
        analysis = AnalysisResult(
            duration=100.0,
            silence_intervals=[(10.0, 60.0)],  # 50s silence
        )
        
        segments = planner.plan(analysis)
        
        total_cut = sum(s.duration for s in segments if not s.keep)
        assert total_cut <= 100.0 * 0.3
    
    def test_merge_segments(self, planner):
        """Test segment merging."""
        segments = [
            CutSegment(0.0, 10.0, keep=True),
            CutSegment(10.0, 20.0, keep=True),
            CutSegment(20.0, 30.0, keep=False),
        ]
        
        merged = planner._merge_segments(segments)
        
        assert len(merged) == 2
        assert merged[0].end == 20.0
    
    def test_get_keep_segments(self, planner, analysis_with_silence):
        """Test filtering to kept segments."""
        segments = planner.plan(analysis_with_silence)
        kept = planner.get_keep_segments(segments)
        
        assert all(s.keep for s in kept)
    
    def test_calculate_output_duration(self, planner, analysis_with_silence):
        """Test output duration calculation."""
        segments = planner.plan(analysis_with_silence)
        duration = planner.calculate_output_duration(segments)
        
        # Should be less than original due to cuts
        assert duration <= 60.0


class TestPlanCutsConvenience:
    """Tests for plan_cuts convenience function."""
    
    def test_plan_cuts_function(self):
        """Test convenience function."""
        analysis = AnalysisResult(
            duration=30.0,
            silence_intervals=[(10.0, 15.0)],
        )
        
        segments = plan_cuts(analysis)
        
        assert len(segments) >= 1


# ============= TriggerDetector Tests =============

class TestTriggerDetector:
    """Tests for TriggerDetector class."""
    
    @pytest.fixture
    def detector(self):
        """Create default detector."""
        return TriggerDetector()
    
    def test_detect_high_confidence(self, detector):
        """Test detecting high-confidence triggers."""
        segments = [
            (5.0, "I want you to look at this right here"),
        ]
        
        events = detector.scan(segments)
        
        assert len(events) >= 1
        assert events[0].confidence == "high"
    
    def test_detect_medium_confidence(self, detector):
        """Test detecting medium-confidence triggers."""
        segments = [
            (5.0, "this guy is doing something weird"),
        ]
        
        events = detector.scan(segments)
        
        assert len(events) >= 1
        assert events[0].confidence == "medium"
    
    def test_no_triggers_in_text(self, detector):
        """Test text with no triggers."""
        segments = [
            (5.0, "just talking about something random"),
        ]
        
        events = detector.scan(segments)
        
        assert len(events) == 0
    
    def test_cooldown_applied(self, detector):
        """Test that cooldown prevents rapid triggers."""
        segments = [
            (0.0, "look at this"),
            (1.0, "look at that"),  # Within cooldown
            (10.0, "look at this again"),  # After cooldown
        ]
        
        events = detector.scan(segments)
        
        # Should only get 2 events (second one skipped due to cooldown)
        assert len(events) == 2
        assert events[0].timestamp == 0.0
        assert events[1].timestamp == 10.0
    
    def test_is_trigger_active(self, detector):
        """Test trigger active check."""
        events = [
            TriggerEvent(timestamp=5.0, phrase="look at", confidence="high"),
        ]
        
        # Within cooldown
        assert detector.is_trigger_active(events, 7.0) is True
        
        # After cooldown (default 4s)
        assert detector.is_trigger_active(events, 15.0) is False
    
    def test_get_active_trigger(self, detector):
        """Test getting active trigger."""
        events = [
            TriggerEvent(timestamp=5.0, phrase="look at", confidence="high"),
            TriggerEvent(timestamp=15.0, phrase="right here", confidence="high"),
        ]
        
        # Get trigger active at time 17
        trigger = detector.get_active_trigger(events, 17.0)
        
        assert trigger is not None
        assert trigger.phrase == "right here"
    
    def test_fuzzy_matching(self, detector):
        """Test fuzzy matching for transcription errors."""
        segments = [
            (5.0, "lookit this thing"),  # Common Whisper error
        ]
        
        events = detector.scan(segments)
        
        assert len(events) == 1
        assert events[0].phrase == "look at"
    
    def test_case_insensitive(self, detector):
        """Test case-insensitive matching."""
        segments = [
            (5.0, "LOOK AT THIS"),
        ]
        
        events = detector.scan(segments)
        
        assert len(events) == 1


class TestDetectTriggersConvenience:
    """Tests for detect_triggers convenience function."""
    
    def test_detect_triggers_function(self):
        """Test convenience function."""
        segments = [
            (5.0, "check this out on screen"),
        ]
        
        events = detect_triggers(segments)
        
        assert len(events) >= 1


class TestCutSegment:
    """Tests for CutSegment dataclass."""
    
    def test_duration_property(self):
        """Test duration calculation."""
        segment = CutSegment(start=10.0, end=25.0, keep=True)
        
        assert segment.duration == 15.0


class TestTriggerEvent:
    """Tests for TriggerEvent dataclass."""
    
    def test_create_event(self):
        """Test creating a trigger event."""
        event = TriggerEvent(
            timestamp=5.0,
            phrase="look at",
            confidence="high"
        )
        
        assert event.timestamp == 5.0
        assert event.phrase == "look at"
        assert event.confidence == "high"
