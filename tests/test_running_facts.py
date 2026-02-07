"""
Tests for RunningFacts.
"""

import pytest
from unittest.mock import MagicMock

from core.context.running_facts import RunningFacts


class TestRunningFactsBasic:
    """Basic running facts tests."""
    
    def test_init(self):
        """Test facts initialization."""
        facts = RunningFacts()
        assert len(facts.characters) == 0
        assert len(facts.jokes) == 0
        assert len(facts.predictions) == 0
        assert len(facts.events) == 0


class TestAddMethods:
    """Tests for add methods."""
    
    def test_add_character(self):
        """Test adding a character."""
        facts = RunningFacts()
        facts.add_character("John", "The main villain")
        
        assert "John" in facts.characters
        assert facts.characters["John"] == "The main villain"
        
    def test_add_joke(self):
        """Test adding a joke."""
        facts = RunningFacts()
        facts.add_joke("That's what she said")
        
        assert "That's what she said" in facts.jokes
        
    def test_add_joke_dedup(self):
        """Test that duplicate jokes are not added."""
        facts = RunningFacts()
        facts.add_joke("Same joke")
        facts.add_joke("Same joke")
        
        assert facts.jokes.count("Same joke") == 1
        
    def test_add_joke_limit(self):
        """Test joke count limit."""
        facts = RunningFacts()
        for i in range(15):
            facts.add_joke(f"Joke {i}")
        
        assert len(facts.jokes) == 10
        
    def test_add_prediction(self):
        """Test adding a prediction."""
        facts = RunningFacts()
        facts.add_prediction("He's going to betray them")
        
        assert "He's going to betray them" in facts.predictions
        
    def test_add_event(self):
        """Test adding an event."""
        facts = RunningFacts()
        facts.add_event("Character revealed as villain")
        
        assert "Character revealed as villain" in facts.events


class TestToContextString:
    """Tests for context string generation."""
    
    def test_empty_context(self):
        """Test context string when empty."""
        facts = RunningFacts()
        assert facts.to_context_string() == ""
        
    def test_context_with_characters(self):
        """Test context string with characters."""
        facts = RunningFacts()
        facts.add_character("Alice", "The protagonist")
        
        context = facts.to_context_string()
        assert "CHARACTERS:" in context
        assert "Alice" in context
        
    def test_context_with_all(self):
        """Test context string with all fields."""
        facts = RunningFacts()
        facts.add_character("Bob")
        facts.add_joke("Running gag")
        facts.add_prediction("Plot twist coming")
        facts.add_event("Big reveal")
        
        context = facts.to_context_string()
        assert "CHARACTERS:" in context
        assert "RUNNING JOKES:" in context
        assert "PREDICTIONS:" in context
        assert "KEY EVENTS:" in context


class TestToPromptString:
    """Tests for to_prompt_string alias."""
    
    def test_to_prompt_string(self):
        """Test to_prompt_string returns same as to_context_string."""
        facts = RunningFacts()
        facts.add_character("Test")
        
        assert facts.to_prompt_string() == facts.to_context_string()


class TestUpdateFromCheckpoint:
    """Tests for update_from_checkpoint method."""
    
    def test_update_from_checkpoint_with_key_facts(self):
        """Test updating from checkpoint with key facts."""
        facts = RunningFacts()
        
        checkpoint = MagicMock()
        checkpoint.key_facts = ["Fact 1", "Fact 2"]
        checkpoint.summary = "Summary text"
        
        facts.update_from_checkpoint(checkpoint)
        
        assert "Fact 1" in facts.events
        assert "Fact 2" in facts.events
        
    def test_update_from_checkpoint_no_key_facts(self):
        """Test updating from checkpoint without key facts."""
        facts = RunningFacts()
        
        checkpoint = MagicMock(spec=[])  # No key_facts attribute
        
        facts.update_from_checkpoint(checkpoint)
        # Should not raise


class TestSerialization:
    """Tests for serialization."""
    
    def test_to_dict(self):
        """Test serialization to dict."""
        facts = RunningFacts()
        facts.add_character("Alice")
        facts.add_joke("Funny")
        
        d = facts.to_dict()
        assert "characters" in d
        assert "Alice" in d["characters"]
        
    def test_from_dict(self):
        """Test deserialization from dict."""
        data = {
            "characters": {"Bob": "Hero"},
            "jokes": ["Ha ha"],
            "predictions": [],
            "events": [],
            "custom": {}
        }
        
        facts = RunningFacts.from_dict(data)
        assert "Bob" in facts.characters
        assert "Ha ha" in facts.jokes


class TestClear:
    """Tests for clear method."""
    
    def test_clear(self):
        """Test clearing all facts."""
        facts = RunningFacts()
        facts.add_character("Test")
        facts.add_joke("Joke")
        
        facts.clear()
        
        assert len(facts.characters) == 0
        assert len(facts.jokes) == 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
