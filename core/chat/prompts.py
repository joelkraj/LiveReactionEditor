"""
Prompt template management for chat generation.
Loads and builds prompts from template files.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Dict, Any, Optional
from pathlib import Path

log = logging.getLogger(__name__)


@dataclass
class ChatContext:
    """Context variables for prompt building."""
    mic_transcript: str = ""
    desktop_transcript: str = ""
    intensity: str = "medium"
    session_history: str = ""
    running_facts: str = ""
    recent_chat: str = ""
    pacing_mode: str = "normal"
    video_title: str = ""
    video_description: str = ""
    extra_context: str = ""  # User-provided stream context
    # Chat style (0.0-1.0 normalized values)
    frequency: float = 0.5
    energy: float = 0.5
    roast_level: float = 0.5
    questions: float = 0.5
    confusion: float = 0.5
    spam_bursts: float = 0.5
    callbacks: float = 0.5
    # Computed values for prompt
    num_lines: int = 3
    spam_allowed: bool = False
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "mic_transcript": self.mic_transcript,
            "desktop_transcript": self.desktop_transcript,
            "intensity": self.intensity,
            "session_history": self.session_history,
            "running_facts": self.running_facts,
            "recent_chat": self.recent_chat,
            "pacing_mode": self.pacing_mode,
            "video_title": self.video_title,
            "video_description": self.video_description,
            "extra_context": self.extra_context,
            "frequency": self.frequency,
            "energy": self.energy,
            "roast_level": self.roast_level,
            "questions": self.questions,
            "confusion": self.confusion,
            "spam_bursts": self.spam_bursts,
            "callbacks": self.callbacks,
            "num_lines": self.num_lines,
            "spam_allowed": "TRUE" if self.spam_allowed else "FALSE",
        }


class PromptTemplate:
    """
    Manages prompt templates for LLM calls.
    
    Templates are stored in prompts/v1/ directory.
    Uses simple {variable} substitution.
    
    Usage:
        template = PromptTemplate()
        prompt = template.build_chat_prompt(context)
    """
    
    DEFAULT_CHAT_TEMPLATE = """You are generating Twitch chat messages for a reaction stream.

CURRENT CONTEXT:
Intensity: {intensity}
Pacing: {pacing_mode}

REACTOR'S RECENT WORDS:
{mic_transcript}

VIDEO AUDIO:
{desktop_transcript}

SESSION HISTORY:
{session_history}

RUNNING FACTS:
{running_facts}

RECENT CHAT (avoid repeating):
{recent_chat}

Generate 1-3 short chat messages that react to what's happening. 
Each line should be just the message text (no username).
Be natural, use slang, emotes, and reactions.
"""

    DEFAULT_CHECKPOINT_TEMPLATE = """Summarize these last 5 minutes of a reaction stream in 2-3 sentences.
Focus on: what happened in the video, how the reactor responded, any key moments.

TRANSCRIPT:
{transcript}

SUMMARY:"""

    DEFAULT_RUNNING_FACTS_TEMPLATE = """Extract key facts from this summary that viewers should remember.
Categories: characters (names mentioned), jokes (running gags), predictions, events.
Return JSON format.

SUMMARY:
{summary}

FACTS:"""

    def __init__(self, template_dir: Optional[str] = None):
        """
        Initialize template manager.
        
        Args:
            template_dir: Path to template directory (default: prompts/v1/)
        """
        if template_dir:
            self.template_dir = Path(template_dir)
        else:
            # Default to prompts/v1/ relative to project root
            self.template_dir = Path(__file__).parent.parent.parent / "prompts" / "v1"
            
        self._templates: Dict[str, str] = {}
        self._load_templates()
        
    def _load_templates(self) -> None:
        """Load templates from files or use defaults."""
        # Chat generation template
        chat_path = self.template_dir / "chat_generation.txt"
        if chat_path.exists():
            self._templates["chat"] = chat_path.read_text()
            log.info(f"Loaded chat template from {chat_path}")
        else:
            self._templates["chat"] = self.DEFAULT_CHAT_TEMPLATE
            
        # Checkpoint summary template
        checkpoint_path = self.template_dir / "checkpoint_summary.txt"
        if checkpoint_path.exists():
            self._templates["checkpoint"] = checkpoint_path.read_text()
        else:
            self._templates["checkpoint"] = self.DEFAULT_CHECKPOINT_TEMPLATE
            
        # Running facts template
        facts_path = self.template_dir / "running_facts.txt"
        if facts_path.exists():
            self._templates["facts"] = facts_path.read_text()
        else:
            self._templates["facts"] = self.DEFAULT_RUNNING_FACTS_TEMPLATE
            
    def build_chat_prompt(self, context: ChatContext) -> str:
        """
        Build the chat generation prompt.
        
        Args:
            context: ChatContext with all variables
            
        Returns:
            Formatted prompt string
        """
        template = self._templates.get("chat", self.DEFAULT_CHAT_TEMPLATE)
        return self._substitute(template, context.to_dict())
        
    def build_checkpoint_prompt(self, transcript: str) -> str:
        """Build the checkpoint summary prompt."""
        template = self._templates.get("checkpoint", self.DEFAULT_CHECKPOINT_TEMPLATE)
        return self._substitute(template, {"transcript": transcript})
        
    def build_facts_prompt(self, summary: str) -> str:
        """Build the running facts extraction prompt."""
        template = self._templates.get("facts", self.DEFAULT_RUNNING_FACTS_TEMPLATE)
        return self._substitute(template, {"summary": summary})
        
    def _substitute(self, template: str, variables: Dict[str, Any]) -> str:
        """Substitute variables in template."""
        result = template
        for key, value in variables.items():
            placeholder = "{" + key + "}"
            result = result.replace(placeholder, str(value) if value else "")
        return result
        
    def get_template(self, name: str) -> str:
        """Get a raw template by name."""
        return self._templates.get(name, "")
        
    def reload(self) -> None:
        """Reload templates from disk."""
        self._templates.clear()
        self._load_templates()
