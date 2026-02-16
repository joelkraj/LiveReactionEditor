"""
API client for live chat backend communication.
Delegates to BodaAIClient (Gemini-first, OpenRouter-fallback).
Keeps mock mode for testing.
"""

from __future__ import annotations

import logging
import asyncio
from dataclasses import dataclass
from typing import Optional, AsyncIterator, Dict, Any
import time

log = logging.getLogger(__name__)


@dataclass
class APIResponse:
    """Response from API call."""
    text: str
    tokens_used: int = 0
    model: str = ""
    finish_reason: str = ""


# Model pulled from centralized config (core.config → ai_client)
from core.ai_client import get_models
DEFAULT_MODEL = get_models().get("routine", "gemini-2.5-flash-lite")
FALLBACK_MODELS = []


class APIClient:
    """
    Client for calling our backend API.
    
    Features:
    - Token-based authentication
    - Streaming response handling
    - Retry logic with exponential backoff
    - Mock mode for testing
    
    Usage:
        client = APIClient(base_url="https://api.example.com", token="...")
        async for chunk in client.generate_chat(prompt):
            print(chunk)
    """
    
    def __init__(
        self,
        base_url: str = "",
        token: Optional[str] = None,
        mock_mode: bool = True,
        timeout: float = 30.0,
        max_retries: int = 3,
        model: str = DEFAULT_MODEL,
        fallback_models: Optional[list] = None,
        use_fallback_routing: bool = True
    ):
        """
        Initialize the API client.
        
        Args:
            base_url: Ignored (kept for backward compat)
            token: Ignored (BodaAIClient reads keys from env)
            mock_mode: If True, return fake responses for testing
            timeout: Ignored
            max_retries: Ignored (BodaAIClient handles retries)
            model: Ignored (task-based routing)
            fallback_models: Ignored
            use_fallback_routing: Ignored
        """
        self.mock_mode = mock_mode
        
        self._usage_tokens = 0
        self._request_count = 0
        self._last_model_used = None
        
    async def generate_chat(
        self,
        prompt: str,
        max_tokens: int = 150
    ) -> AsyncIterator[str]:
        """
        Generate chat messages from prompt.
        
        Args:
            prompt: The formatted prompt
            max_tokens: Maximum tokens to generate
            
        Yields:
            Chunks of generated text
        """
        if self.mock_mode:
            async for chunk in self._mock_generate(prompt, max_tokens):
                yield chunk
            return
            
        # Real API call
        async for chunk in self._real_generate(prompt, max_tokens):
            yield chunk
            
    async def _mock_generate(
        self,
        prompt: str,
        max_tokens: int
    ) -> AsyncIterator[str]:
        """Generate mock responses for testing."""
        mock_messages = [
            "POG that was crazy",
            "bruh moment",
            "LMAO",
            "no way",
            "I called it",
        ]
        
        import random
        num_messages = random.randint(1, 3)
        
        for i in range(num_messages):
            await asyncio.sleep(0.1)  # Simulate latency
            yield mock_messages[i % len(mock_messages)]
            
        self._request_count += 1
        self._usage_tokens += max_tokens // 2
        
    async def _real_generate(
        self,
        prompt: str,
        max_tokens: int
    ) -> AsyncIterator[str]:
        """Generate via BodaAIClient async streaming (Gemini-first)."""
        from core.ai_client import get_client
        
        try:
            client = get_client()
            async for chunk in client.chat_stream(
                task="routine",
                prompt=prompt,
                max_tokens=max_tokens,
                temperature=0.7,
            ):
                yield chunk
            self._request_count += 1
            
        except Exception as e:
            log.error(f"Chat stream error: {e}")
            raise APIError(f"Chat generation failed: {e}")
        
    @property
    def usage_tokens(self) -> int:
        """Total tokens used this session."""
        return self._usage_tokens
        
    @property
    def request_count(self) -> int:
        """Total requests made this session."""
        return self._request_count
    
    @property
    def last_model_used(self) -> Optional[str]:
        """The model that served the last request (useful when fallback is enabled)."""
        return self._last_model_used
        
    def reset_usage(self) -> None:
        """Reset usage counters."""
        self._usage_tokens = 0
        self._request_count = 0
        self._last_model_used = None


class APIError(Exception):
    """Base API error."""
    pass


class AuthenticationError(APIError):
    """Authentication failed."""
    pass


class RateLimitError(APIError):
    """Rate limit exceeded."""
    pass
