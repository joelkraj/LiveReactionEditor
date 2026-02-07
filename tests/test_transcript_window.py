"""
Tests for TranscriptWindow.
"""

import pytest
from datetime import datetime, timedelta
from unittest.mock import MagicMock

from core.context.transcript_window import TranscriptWindow, TranscriptEntry


class TestTranscriptWindowBasic:
    """Basic transcript window tests."""
    
    def test_init(self):
        """Test window initialization."""
        window = TranscriptWindow(max_duration_seconds=180)
        assert window.entry_count == 0
        assert window.duration == 0.0
        
    def test_add_entry(self):
        """Test adding transcript entries."""
        window = TranscriptWindow()
        window.add("Hello world", source="mic")
        assert window.entry_count == 1
        
    def test_add_empty_ignored(self):
        """Test that empty text is ignored."""
        window = TranscriptWindow()
        window.add("", source="mic")
        window.add("   ", source="mic")
        assert window.entry_count == 0


class TestTranscriptContext:
    """Tests for context retrieval."""
    
    def test_get_context(self):
        """Test getting formatted context."""
        window = TranscriptWindow()
        window.add("Streamer says hi", source="mic")
        window.add("Video audio plays", source="desktop")
        
        context = window.get_context()
        assert "[REACTOR]" in context
        assert "[VIDEO]" in context
        assert "Streamer says hi" in context
        
    def test_get_mic_only(self):
        """Test getting mic-only context."""
        window = TranscriptWindow()
        window.add("From mic", source="mic")
        window.add("From desktop", source="desktop")
        
        mic = window.get_mic_only()
        assert "From mic" in mic
        assert "From desktop" not in mic
        
    def test_get_desktop_only(self):
        """Test getting desktop-only context."""
        window = TranscriptWindow()
        window.add("From mic", source="mic")
        window.add("From desktop", source="desktop")
        
        desktop = window.get_desktop_only()
        assert "From desktop" in desktop
        assert "From mic" not in desktop


class TestAddSegment:
    """Tests for add_segment method."""
    
    def test_add_segment(self):
        """Test adding a TranscriptSegment."""
        window = TranscriptWindow()
        
        # Mock segment
        segment = MagicMock()
        segment.text = "Segment text"
        segment.confidence = 0.95
        
        window.add_segment("mic", segment)
        assert window.entry_count == 1
        
        context = window.get_context()
        assert "Segment text" in context


class TestGetRecent:
    """Tests for get_recent method."""
    
    def test_get_recent(self):
        """Test getting recent transcript."""
        window = TranscriptWindow()
        window.add("Recent text", source="mic")
        
        result = window.get_recent(duration=60.0)
        assert "Recent text" in result


class TestPruning:
    """Tests for automatic pruning."""
    
    def test_prune_old_entries(self):
        """Test that old entries are pruned."""
        window = TranscriptWindow(max_duration_seconds=60)
        
        # Add old entry
        old_time = datetime.now() - timedelta(seconds=120)
        window._entries.append(TranscriptEntry(
            text="Old entry",
            timestamp=old_time,
            source="mic"
        ))
        
        # Add new entry (triggers prune)
        window.add("New entry", source="mic")
        
        # Old entry should be gone
        assert window.entry_count == 1
        assert "New" in window.get_context()


class TestClear:
    """Tests for clearing the window."""
    
    def test_clear(self):
        """Test clearing all entries."""
        window = TranscriptWindow()
        window.add("Entry 1", source="mic")
        window.add("Entry 2", source="desktop")
        
        window.clear()
        assert window.entry_count == 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
