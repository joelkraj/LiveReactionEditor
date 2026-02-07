"""
Tests for APIClient.
"""

import pytest
import asyncio
from core.chat.api_client import APIClient, APIError, AuthenticationError


class TestAPIClientBasic:
    """Basic API client tests."""
    
    def test_init(self):
        """Test client initialization."""
        client = APIClient(base_url="http://localhost:8000")
        assert client.base_url == "http://localhost:8000"
        
    def test_mock_mode_default(self):
        """Test mock mode is on by default."""
        client = APIClient()
        assert client.mock_mode == True


class TestMockGeneration:
    """Tests for mock generation."""
    
    @pytest.mark.asyncio
    async def test_mock_generate(self):
        """Test mock generation returns text."""
        client = APIClient(mock_mode=True)
        
        chunks = []
        async for chunk in client.generate_chat("Test prompt"):
            chunks.append(chunk)
            
        assert len(chunks) > 0
        assert all(isinstance(c, str) for c in chunks)
        
    @pytest.mark.asyncio
    async def test_mock_tracks_usage(self):
        """Test that mock mode tracks usage."""
        client = APIClient(mock_mode=True)
        
        async for _ in client.generate_chat("Test"):
            pass
            
        assert client.request_count > 0


class TestUsageTracking:
    """Tests for usage tracking."""
    
    def test_initial_usage(self):
        """Test initial usage is zero."""
        client = APIClient()
        assert client.usage_tokens == 0
        assert client.request_count == 0
        
    def test_reset_usage(self):
        """Test resetting usage."""
        client = APIClient()
        client._usage_tokens = 100
        client._request_count = 5
        
        client.reset_usage()
        
        assert client.usage_tokens == 0
        assert client.request_count == 0


class TestExceptions:
    """Tests for exception classes."""
    
    def test_api_error(self):
        """Test APIError exception."""
        error = APIError("Test error")
        assert str(error) == "Test error"
        
    def test_auth_error(self):
        """Test AuthenticationError exception."""
        error = AuthenticationError("Invalid token")
        assert isinstance(error, APIError)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
