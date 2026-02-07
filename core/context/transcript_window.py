"""
Rolling transcript window for maintaining recent context.
Keeps the last 2-3 minutes of transcription for chat generation.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional
from datetime import datetime, timedelta


@dataclass
class TranscriptEntry:
    """A single transcript entry with timestamp."""
    text: str
    timestamp: datetime
    source: str  # 'mic' or 'desktop'
    confidence: float = 1.0


class TranscriptWindow:
    """
    Maintains a rolling window of recent transcripts.
    
    Features:
    - Automatic pruning of old entries
    - Separate mic and desktop tracks
    - Combined view for context
    
    Usage:
        window = TranscriptWindow(max_duration_seconds=180)
        window.add("Hello everyone!", source="mic")
        context = window.get_context()
    """
    
    def __init__(self, max_duration_seconds: float = 180.0):
        self.max_duration = timedelta(seconds=max_duration_seconds)
        self._entries: List[TranscriptEntry] = []
        import threading
        self._lock = threading.RLock()
        
    def add(
        self, 
        text: str, 
        source: str = "mic",
        confidence: float = 1.0,
        timestamp: Optional[datetime] = None
    ) -> None:
        """Add a transcript entry."""
        if not text.strip():
            return
            
        with self._lock:
            if timestamp is None:
                timestamp = datetime.now()
                
            entry = TranscriptEntry(
                text=text.strip(),
                timestamp=timestamp,
                source=source,
                confidence=confidence
            )
            self._entries.append(entry)
            self._prune()
    
    def add_segment(self, source: str, segment) -> None:
        """
        Add a TranscriptSegment from the whisper module.
        
        Args:
            source: 'mic' or 'desktop'
            segment: TranscriptSegment with text, start_time, end_time, confidence
        """
        self.add(
            text=segment.text,
            source=source,
            confidence=getattr(segment, 'confidence', 1.0),
            timestamp=datetime.now()  # Use current time for live context
        )
    
    def get_recent(self, duration: float) -> str:
        """
        Get recent transcript as formatted string.
        
        Args:
            duration: Duration in seconds to retrieve
            
        Returns:
            Formatted transcript string
        """
        return self.get_context(last_n_seconds=duration)
        
    def _prune(self) -> None:
        """Remove entries older than max_duration."""
        if not self._entries:
            return
            
        cutoff = datetime.now() - self.max_duration
        self._entries = [e for e in self._entries if e.timestamp > cutoff]
        
    def get_context(self, last_n_seconds: Optional[float] = None) -> str:
        """
        Get transcript context as a formatted string.
        
        Args:
            last_n_seconds: Only include entries from last N seconds.
                           If None, includes all entries in window.
        """
        self._prune()
        
        if last_n_seconds is not None:
            cutoff = datetime.now() - timedelta(seconds=last_n_seconds)
            entries = [e for e in self._entries if e.timestamp > cutoff]
        else:
            entries = self._entries
            
        if not entries:
            return ""
            
        # Format as labeled transcript
        lines = []
        for entry in entries:
            label = "[REACTOR]" if entry.source == "mic" else "[VIDEO]"
            lines.append(f"{label} {entry.text}")
            
        return "\n".join(lines)
    
    def get_mic_only(self, last_n_seconds: Optional[float] = None) -> str:
        """Get only reactor (mic) transcript."""
        self._prune()
        
        entries = [e for e in self._entries if e.source == "mic"]
        
        if last_n_seconds is not None:
            cutoff = datetime.now() - timedelta(seconds=last_n_seconds)
            entries = [e for e in entries if e.timestamp > cutoff]
            
        return " ".join(e.text for e in entries)
    
    def get_desktop_only(self, last_n_seconds: Optional[float] = None) -> str:
        """Get only video (desktop) transcript."""
        self._prune()
        
        entries = [e for e in self._entries if e.source == "desktop"]
        
        if last_n_seconds is not None:
            cutoff = datetime.now() - timedelta(seconds=last_n_seconds)
            entries = [e for e in entries if e.timestamp > cutoff]
            
        return " ".join(e.text for e in entries)
    
    def clear(self) -> None:
        """Clear all entries."""
        self._entries.clear()
        
    @property
    def entry_count(self) -> int:
        """Number of entries in the window."""
        return len(self._entries)
    
    @property
    def duration(self) -> float:
        """Current duration of transcript in window (seconds)."""
        if len(self._entries) < 2:
            return 0.0
        return (self._entries[-1].timestamp - self._entries[0].timestamp).total_seconds()
