"""
Tests for ChatGenerator.
"""

import pytest
import asyncio
from core.chat.generator import ChatGenerator, ChatMessage


class TestChatGeneratorBasic:
    """Basic generator tests."""
    
    def test_init(self):
        """Test generator initialization."""
        generator = ChatGenerator()
        assert generator is not None
        
    def test_has_username_pool(self):
        """Test that username pool is loaded."""
        generator = ChatGenerator()
        assert len(generator._usernames) > 0


class TestUsernameGeneration:
    """Tests for username generation."""
    
    def test_get_username(self):
        """Test getting a username."""
        generator = ChatGenerator()
        username = generator._get_username()
        
        assert isinstance(username, str)
        assert len(username) > 0


class TestColorGeneration:
    """Tests for color generation."""
    
    def test_get_color(self):
        """Test getting a color."""
        generator = ChatGenerator()
        color = generator._get_color()
        
        assert color.startswith("#")
        assert len(color) == 7


class TestAsyncGeneration:
    """Tests for async message generation."""
    
    @pytest.mark.asyncio
    async def test_generate(self):
        """Test generating messages."""
        generator = ChatGenerator()
        
        messages = []
        async for msg in generator.generate("Test context", max_messages=3):
            messages.append(msg)
            
        assert len(messages) > 0
        assert all(isinstance(m, ChatMessage) for m in messages)
        
    @pytest.mark.asyncio
    async def test_generate_burst(self):
        """Test generating burst messages."""
        generator = ChatGenerator()
        
        messages = []
        async for msg in generator.generate_burst("Context", "hype moment", count=5):
            messages.append(msg)
            
        # Should generate multiple messages
        assert len(messages) > 0


class TestChatMessage:
    """Tests for ChatMessage dataclass."""
    
    def test_create_message(self):
        """Test creating a message."""
        msg = ChatMessage(
            username="TestUser",
            text="Hello world",
            color="#FF0000"
        )
        
        assert msg.username == "TestUser"
        assert msg.text == "Hello world"
        assert msg.color == "#FF0000"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
