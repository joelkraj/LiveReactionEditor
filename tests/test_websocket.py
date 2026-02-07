"""
Tests for WebSocket server.
"""

import pytest
import asyncio
from core.server.websocket import ChatServer, ChatMessage


class TestChatServerBasic:
    """Basic server tests."""
    
    def test_init(self):
        """Test server initialization."""
        server = ChatServer(host="localhost", port=8765)
        assert server.host == "localhost"
        assert server.port == 8765
        
    def test_not_running_initially(self):
        """Test server is not running initially."""
        server = ChatServer()
        assert server.is_running == False
        
    def test_no_clients_initially(self):
        """Test no clients connected initially."""
        server = ChatServer()
        assert server.client_count == 0


class TestChatMessage:
    """Tests for ChatMessage dataclass."""
    
    def test_create_message(self):
        """Test creating a message."""
        msg = ChatMessage(
            type="chat",
            username="TestUser",
            text="Hello",
            color="#00FF00"
        )
        
        assert msg.type == "chat"
        assert msg.username == "TestUser"
        
    def test_default_values(self):
        """Test default values."""
        msg = ChatMessage()
        assert msg.type == "chat"
        assert msg.color == "#FFFFFF"


class TestBroadcast:
    """Tests for broadcast functionality."""
    
    @pytest.mark.asyncio
    async def test_broadcast_no_clients(self):
        """Test broadcast with no clients doesn't error."""
        server = ChatServer()
        msg = ChatMessage(username="test", text="hello")
        
        # Should not raise
        await server.broadcast(msg)


class TestSendChat:
    """Tests for send_chat convenience method."""
    
    @pytest.mark.asyncio
    async def test_send_chat(self):
        """Test send_chat creates proper message."""
        server = ChatServer()
        
        # Should not raise even without clients
        await server.send_chat("user", "message", "#FF0000")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
