"""
Tests for context management.
"""

import pytest
from datetime import datetime, timedelta

from core.context.transcript_window import TranscriptWindow, TranscriptEntry
from core.context.running_facts import RunningFacts
from core.context.checkpoints import CheckpointManager


class TestTranscriptWindow:
    """Tests for TranscriptWindow class."""
    
    def test_init(self):
        """Test window initialization."""
        window = TranscriptWindow(max_duration_seconds=180.0)
        assert window.max_duration == timedelta(seconds=180)
        assert window.entry_count == 0
        
    def test_add_entry(self):
        """Test adding entries."""
        window = TranscriptWindow()
        
        window.add("Hello world", source="mic")
        window.add("Video content", source="desktop")
        
        assert window.entry_count == 2
        
    def test_get_context(self):
        """Test context formatting."""
        window = TranscriptWindow()
        
        window.add("I can't believe this", source="mic")
        window.add("Character says something", source="desktop")
        
        context = window.get_context()
        
        assert "[REACTOR]" in context
        assert "[VIDEO]" in context
        assert "I can't believe this" in context
        
    def test_get_mic_only(self):
        """Test mic-only filtering."""
        window = TranscriptWindow()
        
        window.add("Mic text", source="mic")
        window.add("Desktop text", source="desktop")
        
        mic = window.get_mic_only()
        
        assert "Mic text" in mic
        assert "Desktop text" not in mic
        
    def test_clear(self):
        """Test clearing window."""
        window = TranscriptWindow()
        
        window.add("Some text", source="mic")
        window.clear()
        
        assert window.entry_count == 0


class TestRunningFacts:
    """Tests for RunningFacts class."""
    
    def test_add_character(self):
        """Test adding characters."""
        facts = RunningFacts()
        
        facts.add_character("John", "the main villain")
        facts.add_character("Jane", "the hero")
        
        assert "John" in facts.characters
        assert facts.characters["John"] == "the main villain"
        
    def test_add_joke(self):
        """Test adding jokes."""
        facts = RunningFacts()
        
        facts.add_joke("That's what she said")
        
        assert "That's what she said" in facts.jokes
        
    def test_joke_limit(self):
        """Test joke limit."""
        facts = RunningFacts()
        
        for i in range(15):
            facts.add_joke(f"Joke {i}")
            
        assert len(facts.jokes) == 10  # Max 10
        
    def test_to_context_string(self):
        """Test context string generation."""
        facts = RunningFacts()
        
        facts.add_character("Bob", "the sidekick")
        facts.add_joke("Classic meme")
        
        context = facts.to_context_string()
        
        assert "CHARACTERS:" in context
        assert "Bob" in context
        assert "RUNNING JOKES:" in context
        
    def test_serialization(self):
        """Test dict serialization."""
        facts = RunningFacts()
        facts.add_character("Test", "char")
        
        data = facts.to_dict()
        restored = RunningFacts.from_dict(data)
        
        assert "Test" in restored.characters


class TestCheckpointManager:
    """Tests for CheckpointManager class."""
    
    def test_init(self):
        """Test manager initialization."""
        manager = CheckpointManager(interval_minutes=5, max_checkpoints=6)
        assert manager.checkpoint_count == 0
        
    def test_no_checkpoint_initially(self):
        """Test no checkpoint on first tick."""
        manager = CheckpointManager()
        
        result = manager.tick("Some transcript")
        
        assert result is None
        
    def test_get_history_empty(self):
        """Test empty history."""
        manager = CheckpointManager()
        
        assert manager.get_history() == ""


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
