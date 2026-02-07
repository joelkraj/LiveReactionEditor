"""
Tests for PacingEngine.
"""

import pytest
import time
from unittest.mock import patch

from core.chat.pacing import PacingEngine, ActivityLevel, PacingDecision


class TestPacingEngineBasic:
    """Basic pacing engine tests."""
    
    def test_init(self):
        """Test engine initialization."""
        engine = PacingEngine()
        assert engine.base_interval == 4.0
        
    def test_first_tick_generates(self):
        """Test that first tick always generates."""
        engine = PacingEngine()
        
        decision = engine.tick(activity_level=0.5)
        
        assert decision.should_generate == True
        assert decision.message_count >= 1


class TestActivityClassification:
    """Tests for activity level classification."""
    
    def test_silent_activity(self):
        """Test silent activity classification."""
        engine = PacingEngine()
        
        level = engine._classify_activity(0.05, False)
        assert level == ActivityLevel.SILENT
        
    def test_low_activity(self):
        """Test low activity classification."""
        engine = PacingEngine()
        
        level = engine._classify_activity(0.2, False)
        assert level == ActivityLevel.LOW
        
    def test_normal_activity(self):
        """Test normal activity classification."""
        engine = PacingEngine()
        
        level = engine._classify_activity(0.5, False)
        assert level == ActivityLevel.NORMAL
        
    def test_high_activity(self):
        """Test high activity classification."""
        engine = PacingEngine()
        
        level = engine._classify_activity(0.8, False)
        assert level == ActivityLevel.HIGH
        
    def test_spike_triggers_hype(self):
        """Test that spike triggers hype mode."""
        engine = PacingEngine()
        
        level = engine._classify_activity(0.3, True)
        assert level == ActivityLevel.HYPE


class TestPacingTiming:
    """Tests for pacing timing logic."""
    
    def test_respects_interval(self):
        """Test that interval is respected."""
        engine = PacingEngine(base_interval=5.0)
        
        # First tick generates
        engine.tick(activity_level=0.5)
        
        # Second tick should wait
        decision = engine.tick(activity_level=0.5)
        
        assert decision.should_generate == False
        assert decision.delay_seconds > 0


class TestHypeMode:
    """Tests for hype/burst mode."""
    
    def test_hype_generates_more(self):
        """Test that hype mode generates more messages."""
        engine = PacingEngine()
        
        # First tick
        engine.tick(activity_level=0.1)
        
        # Force enough time to pass
        engine._last_generation_time = time.time() - 10
        
        # Hype tick
        decision = engine.tick(activity_level=0.9, is_spike=True)
        
        assert decision.should_generate == True
        assert decision.message_count > 1


class TestReset:
    """Tests for reset functionality."""
    
    def test_reset(self):
        """Test engine reset."""
        engine = PacingEngine()
        
        engine.tick(activity_level=0.5)
        engine.reset()
        
        # After reset, first tick should generate again
        decision = engine.tick(activity_level=0.5)
        assert decision.should_generate == True


class TestForceBurst:
    """Tests for force burst functionality."""
    
    def test_force_burst(self):
        """Test forcing a burst."""
        engine = PacingEngine()
        
        engine.tick(activity_level=0.5)
        engine.force_burst(count=5)
        
        # Should have reset timing
        assert engine._last_generation_time is not None


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
