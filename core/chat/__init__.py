# Chat Module
"""
Chat generation for live simulated Twitch chat.
- api_client.py: Calls our backend (NOT direct OpenRouter)
- prompts.py: Prompt loading + variable substitution
- generator.py: Generation + streaming lines
- pacing.py: Deterministic chat timing engine
- dedupe.py: Anti-repeat buffer
"""

from core.chat.generator import ChatGenerator
from core.chat.pacing import PacingEngine

__all__ = ["ChatGenerator", "PacingEngine"]
