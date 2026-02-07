"""
Tests for TranscriptSync.
"""

import pytest
from core.context.transcript_sync import TranscriptSync, TranscriptLine, SyncResult


class TestTranscriptSyncBasic:
    """Basic sync tests."""
    
    def test_init(self):
        """Test sync initialization."""
        sync = TranscriptSync()
        assert not sync.is_loaded
        
    def test_load_transcript(self):
        """Test loading transcript."""
        sync = TranscriptSync()
        lines = [
            TranscriptLine("Hello world", 0.0, 5.0),
            TranscriptLine("How are you", 5.0, 10.0),
        ]
        
        sync.load_transcript(lines)
        assert sync.is_loaded


class TestPositionUpdate:
    """Tests for position updating."""
    
    def test_update_position_no_transcript(self):
        """Test update with no transcript loaded."""
        sync = TranscriptSync()
        result = sync.update_position("Some text")
        
        assert result.confidence == 0.0
        assert result.matched_index == -1
        
    def test_update_position_match(self):
        """Test successful position match."""
        sync = TranscriptSync()
        lines = [
            TranscriptLine("Hello world", 0.0, 5.0),
            TranscriptLine("How are you doing today", 5.0, 10.0),
            TranscriptLine("I am doing fine", 10.0, 15.0),
        ]
        sync.load_transcript(lines)
        
        result = sync.update_position("How are you doing")
        
        assert result.confidence > 0.5
        assert "How are you" in result.matched_text
        
    def test_update_position_low_confidence(self):
        """Test update with no good match."""
        sync = TranscriptSync(match_threshold=90)
        lines = [
            TranscriptLine("Hello world", 0.0, 5.0),
        ]
        sync.load_transcript(lines)
        
        result = sync.update_position("Something completely different")
        
        # Should return unknown result
        assert result.matched_index == -1


class TestManualOverride:
    """Tests for manual position override."""
    
    def test_set_manual_position(self):
        """Test setting manual position."""
        sync = TranscriptSync()
        lines = [
            TranscriptLine("Line one", 0.0, 5.0),
            TranscriptLine("Line two", 5.0, 10.0),
        ]
        sync.load_transcript(lines)
        
        sync.set_manual_position(7.5)
        
        result = sync.update_position("Ignored text")
        
        assert result.confidence == 1.0
        assert result.estimated_position == 7.5


class TestCurrentPosition:
    """Tests for current position tracking."""
    
    def test_current_position(self):
        """Test current position property."""
        sync = TranscriptSync()
        lines = [
            TranscriptLine("Test line", 5.0, 10.0),
        ]
        sync.load_transcript(lines)
        
        sync.update_position("Test line")
        
        assert sync.current_position == 5.0


class TestClear:
    """Tests for clearing state."""
    
    def test_clear(self):
        """Test clearing sync state."""
        sync = TranscriptSync()
        lines = [TranscriptLine("Test", 0.0, 5.0)]
        sync.load_transcript(lines)
        
        sync.clear()
        
        assert not sync.is_loaded


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
