# Context Module
"""
Context management for maintaining coherent chat over long sessions.
- transcript_window.py: Rolling 2-3 minute transcript buffer
- checkpoints.py: Periodic summary generation and storage
- running_facts.py: Structured state (characters, predictions, jokes)
- transcript_sync.py: Fuzzy match Whisper output to provided transcript
- youtube.py: YouTube metadata fetch
"""

from core.context.transcript_window import TranscriptWindow
from core.context.checkpoints import CheckpointManager
from core.context.running_facts import RunningFacts

__all__ = ["TranscriptWindow", "CheckpointManager", "RunningFacts"]
