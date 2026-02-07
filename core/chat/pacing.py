"""
Pacing engine for chat generation timing.
Deterministically decides chat rate based on audio activity.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from enum import Enum
from typing import Optional
import time

log = logging.getLogger(__name__)


class ActivityLevel(Enum):
    """Current activity level."""
    SILENT = "silent"
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    HYPE = "hype"


@dataclass
class PacingDecision:
    """Decision from the pacing engine."""
    should_generate: bool
    message_count: int = 1
    delay_seconds: float = 0.0
    reason: str = ""


def lerp(a: float, b: float, t: float) -> float:
    """Linear interpolation between a and b by t (0.0-1.0)."""
    return a + (b - a) * t


class PacingEngine:
    """
    Determines when and how many chat messages to generate.
    
    Now driven by chat_style sliders:
    - frequency (0-1): Controls batches per minute (2-14 BPM)
    - energy (0-1): Controls message count per batch
    
    Usage:
        pacing = PacingEngine()
        pacing.update_style(chat_style)  # Live update from UI
        decision = pacing.tick(activity_level=0.7, is_spike=True)
    """
    
    def __init__(
        self,
        base_interval: float = 4.0,
        min_interval: float = 1.5,
        max_interval: float = 15.0,
    ):
        self._default_base = base_interval
        self._default_min = min_interval
        self._default_max = max_interval
        self.base_interval = base_interval
        self.min_interval = min_interval
        self.max_interval = max_interval
        self._last_generation_time: Optional[float] = None
        self._consecutive_silence: int = 0
        # Chat style (live tunable)
        self._frequency = 0.5
        self._energy = 0.5
        self._spam_bursts = 0.5
        self._burst_window_active = False
    
    def update_style(self, chat_style: dict) -> None:
        """Update pacing from chat style sliders (live, no restart)."""
        self._frequency = chat_style.get("frequency", 0.5)
        self._energy = chat_style.get("energy", 0.5)
        self._spam_bursts = chat_style.get("spam_bursts", 0.5)
        
        # Frequency -> timing: target 2-14 batches per minute
        target_bpm = lerp(2.0, 14.0, self._frequency)
        self.base_interval = 60.0 / target_bpm
        self.min_interval = self.base_interval * 0.65
        self.max_interval = self.base_interval * 1.35
        
        log.debug(f"Pacing updated: freq={self._frequency:.2f} -> {target_bpm:.1f} BPM, interval={self.base_interval:.1f}s")
    
    def compute_line_count(self, is_burst: bool = False) -> int:
        """Compute number of lines based on energy slider."""
        import random
        lines_min = round(lerp(2, 4, self._energy))
        lines_max = round(lerp(4, 7, self._energy))
        
        if is_burst:
            lines_min += 1
            lines_max += 2
            lines_max = min(lines_max, 10)
        
        return random.randint(lines_min, lines_max)
    
    def is_spam_allowed(self) -> bool:
        """Check if spam/copypasta is allowed (burst + slider >= 0.5)."""
        return self._burst_window_active and self._spam_bursts >= 0.5
    
    def set_burst_window(self, active: bool) -> None:
        """Set burst window state (from spike detection)."""
        self._burst_window_active = active
        
    def _classify_activity(self, activity_level: float, is_spike: bool) -> ActivityLevel:
        """Classify activity level from metrics."""
        if is_spike:
            return ActivityLevel.HYPE
        elif activity_level < 0.1:
            return ActivityLevel.SILENT
        elif activity_level < 0.3:
            return ActivityLevel.LOW
        elif activity_level < 0.6:
            return ActivityLevel.NORMAL
        else:
            return ActivityLevel.HIGH
    
    def tick(
        self,
        activity_level: float = 0.5,
        is_spike: bool = False,
    ) -> PacingDecision:
        """
        Evaluate if we should generate chat now.
        
        Interval is now driven by frequency slider (2-14 BPM).
        Activity level can modify interval slightly:
        - HYPE: interval * 0.75
        - SILENT: interval * 1.15
        
        Args:
            activity_level: 0.0 to 1.0 normalized activity
            is_spike: True if sudden spike detected
            
        Returns:
            PacingDecision with generation parameters
        """
        import random
        now = time.time()
        
        # First call
        if self._last_generation_time is None:
            self._last_generation_time = now
            return PacingDecision(
                should_generate=True,
                message_count=self.compute_line_count(is_spike),
                reason="Initial message"
            )
        
        elapsed = now - self._last_generation_time
        activity = self._classify_activity(activity_level, is_spike)
        self.set_burst_window(activity in (ActivityLevel.HYPE, ActivityLevel.HIGH))
        
        # Base interval from frequency slider, with jitter
        interval = random.uniform(self.min_interval, self.max_interval)
        
        # Activity modifies interval slightly
        if activity == ActivityLevel.HYPE:
            interval *= 0.75
        elif activity == ActivityLevel.SILENT:
            interval *= 1.15
            self._consecutive_silence += 1
            
        # Check if enough time has passed
        if elapsed < interval:
            return PacingDecision(
                should_generate=False,
                delay_seconds=interval - elapsed,
                reason=f"Waiting ({interval - elapsed:.1f}s remaining)"
            )
            
        # Time to generate
        self._last_generation_time = now
        if activity != ActivityLevel.SILENT:
            self._consecutive_silence = 0
        
        # Line count computed from energy slider
        count = self.compute_line_count(is_burst=(activity in (ActivityLevel.HYPE, ActivityLevel.HIGH)))
            
        return PacingDecision(
            should_generate=True,
            message_count=count,
            reason=f"{activity.value} activity"
        )
    
    def force_burst(self, count: int = 5) -> None:
        """Force a burst of messages (resets timing)."""
        self._last_generation_time = time.time()
        
    def reset(self) -> None:
        """Reset the pacing engine."""
        self._last_generation_time = None
        self._consecutive_silence = 0
