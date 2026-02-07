# Whisper Module
"""
Speech-to-text transcription using faster-whisper.
- types.py: TranscriptSegment, WhisperConfig, WhisperStatus
- streaming.py: Real-time transcription with GPU fallback
"""

from core.whisper.types import TranscriptSegment, WhisperConfig, WhisperStatus
from core.whisper.streaming import WhisperTranscriber, StreamingTranscriber

__all__ = [
    "TranscriptSegment",
    "WhisperConfig",
    "WhisperStatus",
    "WhisperTranscriber",
    "StreamingTranscriber",  # Backwards compatible alias
]
