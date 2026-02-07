"""
Transcript synchronization for matching Whisper output to provided transcripts.
Uses fuzzy matching to track position in source video transcript.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import List, Optional, Tuple
from rapidfuzz import fuzz, process

log = logging.getLogger(__name__)


@dataclass
class SyncResult:
    """Result of a sync operation."""
    estimated_position: float  # Position in seconds
    confidence: float  # 0.0 to 1.0
    matched_text: str  # The text that was matched
    matched_index: int  # Index in the source transcript


@dataclass
class TranscriptLine:
    """A single line from a source transcript."""
    text: str
    start_time: float  # Seconds
    end_time: float  # Seconds


class TranscriptSync:
    """
    Syncs live Whisper output to a provided source transcript.
    
    Features:
    - Fuzzy text matching using rapidfuzz
    - Position estimation with confidence scoring
    - Pause/rewind/skip detection
    - Manual override support
    
    Usage:
        sync = TranscriptSync()
        sync.load_transcript(lines)
        result = sync.update_position("whisper text here")
    """
    
    def __init__(
        self,
        match_threshold: float = 70.0,
        window_size: int = 10,
        min_confidence: float = 0.5
    ):
        """
        Initialize the sync engine.
        
        Args:
            match_threshold: Minimum fuzzy match score (0-100)
            window_size: Number of lines to search around current position
            min_confidence: Minimum confidence to report position
        """
        self.match_threshold = match_threshold
        self.window_size = window_size
        self.min_confidence = min_confidence
        
        self._transcript: List[TranscriptLine] = []
        self._current_index: int = 0
        self._last_position: float = 0.0
        self._manual_override: Optional[float] = None
        
    def load_transcript(self, lines: List[TranscriptLine]) -> None:
        """Load source transcript."""
        self._transcript = lines
        self._current_index = 0
        self._last_position = 0.0
        log.info(f"Loaded {len(lines)} transcript lines")
        
    def update_position(self, whisper_text: str) -> SyncResult:
        """
        Update position estimate based on Whisper output.
        
        Args:
            whisper_text: Recent text from Whisper transcription
            
        Returns:
            SyncResult with position estimate and confidence
        """
        if not self._transcript:
            return SyncResult(
                estimated_position=0.0,
                confidence=0.0,
                matched_text="",
                matched_index=-1
            )
            
        # Check manual override
        if self._manual_override is not None:
            position = self._manual_override
            self._manual_override = None
            return SyncResult(
                estimated_position=position,
                confidence=1.0,
                matched_text="[manual override]",
                matched_index=self._find_index_at_time(position)
            )
            
        # Define search window around current position
        start_idx = max(0, self._current_index - self.window_size // 2)
        end_idx = min(len(self._transcript), self._current_index + self.window_size)
        
        # Extract text from window
        search_texts = [
            line.text for line in self._transcript[start_idx:end_idx]
        ]
        
        if not search_texts:
            return self._unknown_result()
            
        # Fuzzy match
        match = process.extractOne(
            whisper_text,
            search_texts,
            scorer=fuzz.ratio
        )
        
        if match is None or match[1] < self.match_threshold:
            return self._unknown_result()
            
        matched_text, score, match_idx = match
        actual_idx = start_idx + match_idx
        matched_line = self._transcript[actual_idx]
        
        # Calculate confidence
        confidence = score / 100.0
        
        # Detect skip/rewind
        if abs(actual_idx - self._current_index) > self.window_size:
            log.info(f"Detected skip from index {self._current_index} to {actual_idx}")
            
        # Update tracking
        self._current_index = actual_idx
        self._last_position = matched_line.start_time
        
        return SyncResult(
            estimated_position=matched_line.start_time,
            confidence=confidence,
            matched_text=matched_text,
            matched_index=actual_idx
        )
        
    def _unknown_result(self) -> SyncResult:
        """Return an unknown position result."""
        return SyncResult(
            estimated_position=self._last_position,
            confidence=0.0,
            matched_text="",
            matched_index=-1
        )
        
    def _find_index_at_time(self, time_sec: float) -> int:
        """Find transcript index at a given time."""
        for i, line in enumerate(self._transcript):
            if line.start_time <= time_sec <= line.end_time:
                return i
        return 0
        
    def set_manual_position(self, time_sec: float) -> None:
        """
        Manually override the current position.
        
        Args:
            time_sec: Position in seconds
        """
        self._manual_override = time_sec
        self._last_position = time_sec
        self._current_index = self._find_index_at_time(time_sec)
        log.info(f"Manual override to position {time_sec}s")
        
    @property
    def current_position(self) -> float:
        """Get current estimated position in seconds."""
        return self._last_position
        
    @property
    def is_loaded(self) -> bool:
        """Check if a transcript is loaded."""
        return len(self._transcript) > 0
        
    def clear(self) -> None:
        """Clear the transcript and reset state."""
        self._transcript.clear()
        self._current_index = 0
        self._last_position = 0.0
        self._manual_override = None
