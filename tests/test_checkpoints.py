"""
Tests for CheckpointManager.
"""

import pytest
from datetime import datetime, timedelta
from unittest.mock import Mock

from core.context.checkpoints import CheckpointManager, Checkpoint


class TestCheckpointManagerBasic:
    """Basic checkpoint manager tests."""
    
    def test_init(self):
        """Test manager initialization."""
        manager = CheckpointManager(interval_minutes=5, max_checkpoints=6)
        assert manager.checkpoint_count == 0
        
    def test_no_checkpoint_before_interval(self):
        """Test that no checkpoint is created before interval passes."""
        manager = CheckpointManager(interval_minutes=5)
        
        result = manager.tick("Some transcript")
        assert result is None  # First tick just initializes
        
        result = manager.tick("More transcript")
        assert result is None  # Not enough time passed


class TestCheckpointGeneration:
    """Tests for checkpoint generation."""
    
    def test_checkpoint_with_summarize_fn(self):
        """Test checkpoint with custom summarize function."""
        summarize_mock = Mock(return_value="Summary of transcript")
        manager = CheckpointManager(
            interval_minutes=0,  # Immediate for testing
            summarize_fn=summarize_mock
        )
        
        # First tick initializes
        manager.tick("Transcript 1")
        
        # Force time to pass
        manager._last_checkpoint_time = datetime.now() - timedelta(minutes=1)
        
        result = manager.tick("Transcript 2")
        
        assert result is not None
        assert result.summary == "Summary of transcript"
        summarize_mock.assert_called_with("Transcript 2")
        
    def test_checkpoint_fallback_truncation(self):
        """Test checkpoint without summarize function."""
        manager = CheckpointManager(interval_minutes=0)
        
        manager.tick("Init")
        manager._last_checkpoint_time = datetime.now() - timedelta(minutes=1)
        
        long_text = "A" * 600
        result = manager.tick(long_text)
        
        assert result is not None
        assert len(result.summary) <= 503  # 500 + "..."


class TestGetAllCheckpoints:
    """Tests for get_all_checkpoints method."""
    
    def test_get_all_checkpoints_empty(self):
        """Test get_all_checkpoints when empty."""
        manager = CheckpointManager()
        assert manager.get_all_checkpoints() == []
        
    def test_get_all_checkpoints(self):
        """Test get_all_checkpoints returns list."""
        manager = CheckpointManager(interval_minutes=0)
        
        manager.tick("Init")
        manager._last_checkpoint_time = datetime.now() - timedelta(minutes=1)
        manager.tick("Checkpoint 1")
        manager._last_checkpoint_time = datetime.now() - timedelta(minutes=1)
        manager.tick("Checkpoint 2")
        
        checkpoints = manager.get_all_checkpoints()
        assert len(checkpoints) == 2


class TestGenerateCheckpoint:
    """Tests for generate_checkpoint method."""
    
    def test_generate_checkpoint(self):
        """Test forced checkpoint generation."""
        summarize_mock = Mock(return_value="Forced summary")
        manager = CheckpointManager(summarize_fn=summarize_mock)
        
        result = manager.generate_checkpoint("Force this transcript")
        
        assert result == "Forced summary"
        assert manager.checkpoint_count == 1
        
    def test_generate_checkpoint_no_fn(self):
        """Test generate_checkpoint without summarize function."""
        manager = CheckpointManager()
        result = manager.generate_checkpoint("Some text")
        assert result is None


class TestCheckpointDataclass:
    """Tests for Checkpoint dataclass."""
    
    def test_checkpoint_fields(self):
        """Test Checkpoint has all required fields."""
        cp = Checkpoint(
            timestamp=datetime.now(),
            summary="Test summary",
            interval_minutes=5,
            key_facts=["Fact 1", "Fact 2"],
            time_range=(0.0, 300.0)
        )
        
        assert cp.summary == "Test summary"
        assert len(cp.key_facts) == 2
        assert cp.time_range == (0.0, 300.0)


class TestGetHistory:
    """Tests for get_history method."""
    
    def test_get_history_empty(self):
        """Test get_history when empty."""
        manager = CheckpointManager()
        assert manager.get_history() == ""
        
    def test_get_history_formatted(self):
        """Test get_history returns formatted string."""
        manager = CheckpointManager(interval_minutes=0)
        
        manager.tick("Init")
        manager._last_checkpoint_time = datetime.now() - timedelta(minutes=1)
        manager.tick("Some transcript")
        
        history = manager.get_history()
        assert "SESSION HISTORY" in history


class TestClear:
    """Tests for clear method."""
    
    def test_clear(self):
        """Test clearing checkpoints."""
        manager = CheckpointManager(interval_minutes=0)
        
        manager.tick("Init")
        manager._last_checkpoint_time = datetime.now() - timedelta(minutes=1)
        manager.tick("Checkpoint")
        
        manager.clear()
        assert manager.checkpoint_count == 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
