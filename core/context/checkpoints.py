"""
Checkpoint manager for long-session memory.
Generates and stores periodic summaries at 5-minute intervals.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import List, Optional, Callable, Awaitable
from datetime import datetime, timedelta

log = logging.getLogger(__name__)


@dataclass
class Checkpoint:
    """A checkpoint summary."""
    timestamp: datetime
    summary: str
    interval_minutes: int
    key_facts: List[str] = field(default_factory=list)
    time_range: tuple = field(default_factory=lambda: (0.0, 0.0))


class CheckpointManager:
    """
    Manages periodic checkpoint summaries for long sessions.
    
    Features:
    - Generates summary every N minutes
    - Stores last K checkpoints
    - Provides compact session history
    
    Usage:
        manager = CheckpointManager(
            interval_minutes=5,
            max_checkpoints=6,
            summarize_fn=my_summarize_function
        )
        manager.tick(current_transcript)  # Call periodically
        history = manager.get_history()
    """
    
    def __init__(
        self,
        interval_minutes: int = 5,
        summarize_fn: Optional[Callable[[str], Awaitable[str]]] = None,
        facts_fn: Optional[Callable[[str], Awaitable[List[str]]]] = None
    ):
        self.interval = timedelta(minutes=interval_minutes)
        self._checkpoints: List[Checkpoint] = []
        self.summarize_fn = summarize_fn
        self.facts_fn = facts_fn
        self._last_checkpoint_time: Optional[datetime] = None
        
    async def tick(self, transcript: str) -> Optional[Checkpoint]:
        """
        Check if it's time for a new checkpoint.
        
        Args:
            transcript: Current transcript window content
            
        Returns:
            New Checkpoint if one was created, None otherwise
        """
        now = datetime.now()
        
        # Initialize on first call
        if self._last_checkpoint_time is None:
            self._last_checkpoint_time = now
            return None
            
        # Check if interval has passed
        if now - self._last_checkpoint_time < self.interval:
            return None
            
        # Create checkpoint
        summary = ""
        key_facts = []
        
        if self.summarize_fn:
            summary = await self.summarize_fn(transcript)
            if self.facts_fn:
                key_facts = await self.facts_fn(summary)
        else:
            # Fallback: just truncate the transcript
            summary = transcript[:500] + "..." if len(transcript) > 500 else transcript
            
        checkpoint = Checkpoint(
            timestamp=now,
            summary=summary,
            interval_minutes=int(self.interval.total_seconds() / 60),
            key_facts=key_facts
        )
        
        self._checkpoints.append(checkpoint)
        self._last_checkpoint_time = now
        
        log.info(f"Created checkpoint #{len(self._checkpoints)}: {summary[:50]}...")
        return checkpoint
        
    def get_history(self) -> str:
        """Get formatted checkpoint history."""
        if not self._checkpoints:
            return ""
            
        lines = ["=== SESSION HISTORY ==="]
        for i, cp in enumerate(self._checkpoints):
            minutes_ago = int((datetime.now() - cp.timestamp).total_seconds() / 60)
            lines.append(f"[{minutes_ago}m ago] {cp.summary}")
            
        return "\n".join(lines)
    
    def get_latest(self) -> Optional[Checkpoint]:
        """Get the most recent checkpoint."""
        return self._checkpoints[-1] if self._checkpoints else None
    
    def clear(self) -> None:
        """Clear all checkpoints."""
        self._checkpoints.clear()
        self._last_checkpoint_time = None
        
    @property
    def checkpoint_count(self) -> int:
        return len(self._checkpoints)
    
    def get_all_checkpoints(self) -> List[Checkpoint]:
        """Get all stored checkpoints."""
        return list(self._checkpoints)
    
    def get_running_facts(self) -> str:
        """Get consolidated running facts from all checkpoints."""
        all_facts = []
        for cp in self._checkpoints:
            all_facts.extend(cp.key_facts)
        
        if not all_facts:
            return ""
        
        # Deduplicate and return
        unique_facts = list(dict.fromkeys(all_facts))
        return "\n".join(f"- {fact}" for fact in unique_facts[-10:])  # Last 10 facts
    
    def generate_checkpoint(self, transcript_chunk: str) -> Optional[str]:
        """
        Generate a checkpoint from transcript chunk.
        
        This is an alias that forces immediate checkpoint generation.
        
        Args:
            transcript_chunk: The transcript text to summarize
            
        Returns:
            Summary string if generated, None if no summarize_fn
        """
        if self.summarize_fn:
            summary = self.summarize_fn(transcript_chunk)
            checkpoint = Checkpoint(
                timestamp=datetime.now(),
                summary=summary,
                interval_minutes=int(self.interval.total_seconds() / 60)
            )
            self._checkpoints.append(checkpoint)
            return summary
        return None

