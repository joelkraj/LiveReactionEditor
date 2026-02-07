"""
Anti-repetition buffer for chat deduplication.
Prevents duplicate or similar chat messages from appearing.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import List, Set
from collections import deque
from rapidfuzz import fuzz

log = logging.getLogger(__name__)


@dataclass
class ChatLine:
    """A chat line with metadata."""
    username: str
    message: str
    timestamp: float = 0.0
    style: str = "normal"
    
    def to_dict(self):
        return {
            "username": self.username,
            "message": self.message,
            "timestamp": self.timestamp,
            "style": self.style
        }


class DedupeBuffer:
    """
    Rolling buffer for preventing duplicate chat lines.
    
    Features:
    - Fuzzy matching to detect similar messages
    - Username tracking for style variety
    - Configurable buffer size
    
    Usage:
        buffer = DedupeBuffer(size=50)
        if not buffer.is_duplicate(line):
            buffer.add(line)
            send_to_chat(line)
    """
    
    def __init__(
        self,
        size: int = 50,
        similarity_threshold: float = 80.0
    ):
        """
        Initialize the dedupe buffer.
        
        Args:
            size: Maximum number of lines to keep
            similarity_threshold: Fuzzy match threshold (0-100)
        """
        self.size = size
        self.similarity_threshold = similarity_threshold
        self._buffer: deque = deque(maxlen=size)
        self._recent_usernames: deque = deque(maxlen=20)
        
    def is_duplicate(self, line: ChatLine) -> bool:
        """
        Check if a line is a duplicate of recent messages.
        
        Args:
            line: The chat line to check
            
        Returns:
            True if the message is too similar to a recent one
        """
        message = line.message.lower().strip()
        
        for existing in self._buffer:
            existing_msg = existing.message.lower().strip()
            
            # Check exact match
            if message == existing_msg:
                log.debug(f"Exact duplicate: {message[:30]}...")
                return True
                
            # Check fuzzy match
            similarity = fuzz.ratio(message, existing_msg)
            if similarity >= self.similarity_threshold:
                log.debug(f"Similar duplicate ({similarity:.0f}%): {message[:30]}...")
                return True
                
        return False
        
    def add(self, line: ChatLine) -> None:
        """Add a line to the buffer."""
        self._buffer.append(line)
        self._recent_usernames.append(line.username)
        
    def get_recent_for_prompt(self, count: int = 10) -> str:
        """
        Get recent lines formatted for LLM prompt.
        
        Args:
            count: Number of lines to include
            
        Returns:
            Formatted string of recent chat
        """
        recent = list(self._buffer)[-count:]
        
        if not recent:
            return ""
            
        lines = []
        for chat in recent:
            lines.append(f"{chat.username}: {chat.message}")
            
        return "\n".join(lines)
        
    def get_recent_usernames(self) -> List[str]:
        """Get list of recently used usernames."""
        return list(self._recent_usernames)
        
    def should_vary_voice(self, username: str) -> bool:
        """
        Check if we should avoid this username for variety.
        
        Args:
            username: The username to check
            
        Returns:
            True if the username was used too recently
        """
        recent = list(self._recent_usernames)[-5:]
        return username in recent
        
    def clear(self) -> None:
        """Clear the buffer."""
        self._buffer.clear()
        self._recent_usernames.clear()
        
    @property
    def line_count(self) -> int:
        """Number of lines in the buffer."""
        return len(self._buffer)
