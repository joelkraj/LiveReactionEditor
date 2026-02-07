"""
Tests for DedupeBuffer.
"""

import pytest
from core.chat.dedupe import DedupeBuffer, ChatLine


class TestDedupeBufferBasic:
    """Basic dedupe buffer tests."""
    
    def test_init(self):
        """Test buffer initialization."""
        buffer = DedupeBuffer(size=50)
        assert buffer.line_count == 0
        
    def test_add_line(self):
        """Test adding a line."""
        buffer = DedupeBuffer()
        line = ChatLine(username="user1", message="Hello")
        
        buffer.add(line)
        assert buffer.line_count == 1


class TestDuplicateDetection:
    """Tests for duplicate detection."""
    
    def test_exact_duplicate(self):
        """Test exact duplicate detection."""
        buffer = DedupeBuffer()
        
        line1 = ChatLine(username="user1", message="Hello world")
        buffer.add(line1)
        
        line2 = ChatLine(username="user2", message="Hello world")
        assert buffer.is_duplicate(line2) == True
        
    def test_fuzzy_duplicate(self):
        """Test fuzzy duplicate detection."""
        buffer = DedupeBuffer(similarity_threshold=80)
        
        line1 = ChatLine(username="user1", message="This is amazing!")
        buffer.add(line1)
        
        line2 = ChatLine(username="user2", message="This is amazinggg")
        assert buffer.is_duplicate(line2) == True
        
    def test_not_duplicate(self):
        """Test non-duplicate detection."""
        buffer = DedupeBuffer()
        
        line1 = ChatLine(username="user1", message="Hello")
        buffer.add(line1)
        
        line2 = ChatLine(username="user2", message="Completely different")
        assert buffer.is_duplicate(line2) == False


class TestRecentForPrompt:
    """Tests for get_recent_for_prompt."""
    
    def test_get_recent_empty(self):
        """Test getting recent from empty buffer."""
        buffer = DedupeBuffer()
        assert buffer.get_recent_for_prompt() == ""
        
    def test_get_recent_formatted(self):
        """Test formatted recent output."""
        buffer = DedupeBuffer()
        buffer.add(ChatLine("user1", "Hello"))
        buffer.add(ChatLine("user2", "Hi there"))
        
        recent = buffer.get_recent_for_prompt(count=2)
        assert "user1: Hello" in recent
        assert "user2: Hi there" in recent


class TestUsernameTracking:
    """Tests for username tracking."""
    
    def test_should_vary_voice(self):
        """Test username variety check."""
        buffer = DedupeBuffer()
        
        for i in range(5):
            buffer.add(ChatLine("repeat_user", f"Message {i}"))
        
        assert buffer.should_vary_voice("repeat_user") == True
        assert buffer.should_vary_voice("new_user") == False


class TestClear:
    """Tests for clear functionality."""
    
    def test_clear(self):
        """Test clearing the buffer."""
        buffer = DedupeBuffer()
        buffer.add(ChatLine("user", "test"))
        
        buffer.clear()
        assert buffer.line_count == 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
