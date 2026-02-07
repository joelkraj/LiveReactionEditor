"""
API client for backend communication.
Handles LLM API calls with authentication and retry logic.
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


# Model configuration per full_plan.md Section 4.4
# Using Gemini as primary since xAI has strict safety filters that block chat simulation
DEFAULT_MODEL = "google/gemini-2.5-flash-lite"
FALLBACK_MODELS = [
    "google/gemini-2.5-flash-lite",
    "google/gemini-2.0-flash-001",
    "openai/gpt-4o-mini",
    "deepseek/deepseek-chat"
]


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
        base_url: str = "https://openrouter.ai/api/v1",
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
            base_url: OpenRouter API base URL
            token: OpenRouter API key
            mock_mode: If True, return fake responses for testing
            timeout: Request timeout in seconds
            max_retries: Maximum retry attempts
            model: Primary model to use (default: grok-4.1-fast)
            fallback_models: List of fallback models for OpenRouter routing
            use_fallback_routing: Enable OpenRouter's built-in fallback
        """
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.mock_mode = mock_mode
        self.timeout = timeout
        self.max_retries = max_retries
        self.model = model
        self.fallback_models = fallback_models or FALLBACK_MODELS
        self.use_fallback_routing = use_fallback_routing
        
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
        """Make real API call with retries."""
        import httpx
        
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://livereactioneditor.com",
            "X-Title": "LiveReactionEditor"
        }
        
        # OpenRouter payload - standard OpenAI-compatible format
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
            "stream": True
        }
        
        # OpenRouter provider preferences for fallback (optional)
        # Only add if we have fallback models configured
        if self.use_fallback_routing and self.fallback_models and len(self.fallback_models) > 1:
            payload["provider"] = {
                "order": ["xAI", "Google", "DeepSeek", "OpenAI"],
                "allow_fallbacks": True
            }
        
        last_error = None
        import json
        
        # Ensure base URL is correct for chat completions
        api_url = f"{self.base_url}/chat/completions"

        for attempt in range(self.max_retries):
            try:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    async with client.stream(
                        "POST",
                        api_url,
                        headers=headers,
                        json=payload
                    ) as response:
                        if response.status_code == 429:
                            # Rate limited
                            wait_time = 2 ** attempt
                            log.warning(f"Rate limited, waiting {wait_time}s")
                            await asyncio.sleep(wait_time)
                            continue
                        
                        # Log error response body for debugging
                        if response.status_code >= 400:
                            error_body = await response.aread()
                            log.error(f"API error {response.status_code}: {error_body.decode()}")
                            
                        response.raise_for_status()
                        
                        async for line in response.aiter_lines():
                            if line.startswith("data: "):
                                chunk = line[6:].strip()
                                if chunk == "[DONE]":
                                    break
                                try:
                                    data = json.loads(chunk)
                                    if "choices" in data and len(data["choices"]) > 0:
                                        delta = data["choices"][0].get("delta", {})
                                        if "content" in delta:
                                            yield delta["content"]
                                except json.JSONDecodeError:
                                    continue
                                    
                        self._request_count += 1
                        return
                        
            except httpx.HTTPStatusError as e:
                log.error(f"HTTP error: {e}")
                last_error = e
                if e.response.status_code == 401:
                    raise AuthenticationError("Invalid token")
                    
            except httpx.TimeoutException as e:
                log.error(f"Timeout on attempt {attempt + 1}")
                last_error = e
                
            except Exception as e:
                log.error(f"API error: {e}")
                last_error = e
                
            # Exponential backoff
            if attempt < self.max_retries - 1:
                wait_time = 2 ** attempt
                await asyncio.sleep(wait_time)
                
        raise APIError(f"Failed after {self.max_retries} attempts: {last_error}")
        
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
