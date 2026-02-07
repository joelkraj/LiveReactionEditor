"""
Running facts for structured session state.
Tracks characters, predictions, jokes, and other persistent state.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
from datetime import datetime
import json


@dataclass
class RunningFacts:
    """
    Structured state maintained throughout a session.
    
    Tracks:
    - Characters mentioned (names, descriptions)
    - Running jokes and memes
    - Predictions made by reactor or chat
    - Key events that happened
    
    Usage:
        facts = RunningFacts()
        facts.add_character("John", "the villain from earlier")
        facts.add_joke("That's what she said")
        context = facts.to_context_string()
    """
    
    characters: Dict[str, str] = field(default_factory=dict)
    jokes: List[str] = field(default_factory=list)
    predictions: List[str] = field(default_factory=list)
    events: List[str] = field(default_factory=list)
    custom: Dict[str, Any] = field(default_factory=dict)
    
    def add_character(self, name: str, description: str = "") -> None:
        """Add or update a character."""
        self.characters[name] = description
        
    def add_joke(self, joke: str) -> None:
        """Add a running joke/meme."""
        if joke not in self.jokes:
            self.jokes.append(joke)
            # Keep last 10
            if len(self.jokes) > 10:
                self.jokes = self.jokes[-10:]
                
    def add_prediction(self, prediction: str) -> None:
        """Add a prediction made during the session."""
        if prediction not in self.predictions:
            self.predictions.append(prediction)
            if len(self.predictions) > 5:
                self.predictions = self.predictions[-5:]
                
    def add_event(self, event: str) -> None:
        """Add a key event that happened."""
        self.events.append(event)
        if len(self.events) > 10:
            self.events = self.events[-10:]
            
    def to_context_string(self) -> str:
        """Format facts as a context string for the LLM."""
        lines = []
        
        if self.characters:
            lines.append("CHARACTERS:")
            for name, desc in self.characters.items():
                lines.append(f"  - {name}: {desc}" if desc else f"  - {name}")
                
        if self.jokes:
            lines.append("RUNNING JOKES:")
            for joke in self.jokes:
                lines.append(f"  - {joke}")
                
        if self.predictions:
            lines.append("PREDICTIONS:")
            for pred in self.predictions:
                lines.append(f"  - {pred}")
                
        if self.events:
            lines.append("KEY EVENTS:")
            for event in self.events[-5:]:
                lines.append(f"  - {event}")
                
        return "\n".join(lines) if lines else ""
    
    def to_dict(self) -> Dict[str, Any]:
        """Serialize to dictionary."""
        return {
            "characters": self.characters,
            "jokes": self.jokes,
            "predictions": self.predictions,
            "events": self.events,
            "custom": self.custom
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "RunningFacts":
        """Deserialize from dictionary."""
        return cls(
            characters=data.get("characters", {}),
            jokes=data.get("jokes", []),
            predictions=data.get("predictions", []),
            events=data.get("events", []),
            custom=data.get("custom", {})
        )
    
    def clear(self) -> None:
        """Clear all facts."""
        self.characters.clear()
        self.jokes.clear()
        self.predictions.clear()
        self.events.clear()
        self.custom.clear()
    
    def update_from_checkpoint(self, checkpoint) -> None:
        """
        Update facts from a checkpoint summary.
        
        Args:
            checkpoint: Checkpoint object with summary and key_facts
        """
        # Add key facts if available
        if hasattr(checkpoint, 'key_facts'):
            for fact in checkpoint.key_facts:
                self.add_event(fact)
        
        # Parse summary for facts (simple heuristic)
        if hasattr(checkpoint, 'summary'):
            summary = checkpoint.summary
            # Look for character mentions (names in quotes or capitalized)
            # This is a simple heuristic - in production, LLM would extract these
            pass
    
    def to_prompt_string(self) -> str:
        """
        Format facts as a string suitable for LLM prompt inclusion.
        Alias for to_context_string().
        """
        return self.to_context_string()

