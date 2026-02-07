"""
Chat generator using LLM API.
Generates chat messages line-by-line for streaming to overlay.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import List, Optional, AsyncIterator
import asyncio

from core.chat.api_client import APIClient, DEFAULT_MODEL, FALLBACK_MODELS
from core.chat.dedupe import DedupeBuffer, ChatLine
from core.chat.prompts import PromptTemplate, ChatContext

log = logging.getLogger(__name__)


@dataclass
class ChatMessage:
    """A generated chat message."""
    username: str
    text: str
    color: str = "#FFFFFF"
    is_emote: bool = False


class ChatGenerator:
    """
    Generates chat messages using LLM.
    
    Features:
    - Streaming generation (yields lines as they come)
    - Configurable prompt templates
    - Username generation
    - Deduplication
    
    Usage:
        generator = ChatGenerator(api_base_url="https://api.example.com")
        async for message in generator.generate(context):
            display(message)
    """
    
    def __init__(
        self,
        api_base_url: str = "https://openrouter.ai/api/v1",
        auth_token: Optional[str] = None,
        mock_mode: bool = True,
        prompts_dir: Optional[str] = None,
        model: str = DEFAULT_MODEL,
        fallback_models: Optional[List[str]] = None,
        use_fallback_routing: bool = True
    ):
        self.api_client = APIClient(
            base_url=api_base_url,
            token=auth_token,
            mock_mode=mock_mode,
            model=model,
            fallback_models=fallback_models or FALLBACK_MODELS,
            use_fallback_routing=use_fallback_routing
        )
        self.prompt_template = PromptTemplate(template_dir=prompts_dir)
        self.dedupe_buffer = DedupeBuffer()
        
        self._usernames = self._load_username_pool()
        
    def _load_username_pool(self) -> List[str]:
        """Load pool of realistic Twitch usernames."""
        return [
            "xXDarkSlayerXx", "PogChampion23", "SleepyVibes_", "NightOwl_Gaming",
            "CoffeeAndCode", "PixelDreamer", "StreamSniper42", "ChillVibesOnly",
            "LootGoblin", "SaltLord99", "WeebKing420", "TouchGrass_",
            "NoobMaster69", "GGEZClap", "ToxicButCute", "LurkingLegend",
            "BackseatGamer", "EmoteSpammer", "F_InTheChat", "RatioKing",
            "CopiumDealer", "BasedTake", "SuspiciousSus", "AngryReacts",
        ]
        
    def _get_username(self) -> str:
        """Get a random username from pool."""
        import random
        return random.choice(self._usernames)
    
    def _get_color(self) -> str:
        """Get a random Twitch-style color."""
        import random
        colors = [
            "#FF0000", "#00FF00", "#0000FF", "#FF00FF", "#00FFFF",
            "#FFD700", "#FF4500", "#9400D3", "#1E90FF", "#32CD32",
            "#FF69B4", "#8A2BE2", "#00FA9A", "#DC143C", "#FF6347"
        ]
        return random.choice(colors)
    
    async def generate(
        self,
        context: ChatContext,
        max_messages: int = 3,
    ) -> AsyncIterator[ChatMessage]:
        """
        Generate chat messages based on context.
        
        Args:
            context: ChatContext with all local state
            max_messages: Maximum messages to generate
            
        Yields:
            ChatMessage objects
        """
        # Build prompt
        context.recent_chat = self.dedupe_buffer.get_recent_for_prompt(count=10)
        prompt = self.prompt_template.build_chat_prompt(context)
        
        log.debug(f"Generating up to {max_messages} messages")
        
        # Call API
        full_response = ""
        async for chunk in self.api_client.generate_chat(prompt):
            full_response += chunk
            
        # Parse response
        import re
        
        # 1. Strip markdown code blocks if present
        if "```" in full_response:
             match = re.search(r"```(?:\w+)?\n?(.*?)```", full_response, re.DOTALL)
             if match:
                 full_response = match.group(1)
        
        # 2. Split lines
        lines = [l.strip() for l in full_response.split("\n") if l.strip()]
        
        # Meta-commentary patterns to skip (model explaining itself)
        meta_patterns = [
            r"^(sure|here|okay|generating|i'll|i will|let me|based on)",
            r"^(the following|these are|here are|i'm ready)",
            r"generate.*chat|chat.*messages|twitch.*chat",
            r"^(attempt|trying|context|session)",
            r"\*\*reactor",  # Model roleplaying as reactor
            r"^\d+\.",  # Numbered lists
            r"^-\s*\*\*",  # Markdown bullet with bold
        ]
        meta_regex = re.compile("|".join(meta_patterns), re.IGNORECASE)
        
        messages_yielded = 0
        for line_text in lines[:max_messages * 3]:  # Check more lines to find valid ones
            # Skip empty lines
            if not line_text:
                continue
            
            # Skip meta-commentary
            if meta_regex.search(line_text):
                continue
            
            # Skip lines that are too long (likely explanations, not chat)
            if len(line_text) > 150:
                continue
                
            # Strip markdown formatting
            line_text = re.sub(r'\*\*([^*]+)\*\*', r'\1', line_text)  # Bold
            line_text = re.sub(r'\*([^*]+)\*', r'\1', line_text)  # Italic
            line_text = line_text.strip('*_`')
                
            # Simple parsing: check if they included a username or just text
            if ":" in line_text:
                parts = line_text.split(":", 1)
                username = parts[0].strip()
                text = parts[1].strip()
                # Remove extra quotes if model added them
                text = text.strip('"\'')
                # Skip if username looks like meta-commentary
                if len(username) > 25 or " " in username.strip():
                    username = self._get_username()
                    text = line_text.strip('"\'')
            else:
                username = self._get_username()
                text = line_text.strip('"\'')
            
            # Final validation
            if not text or len(text) < 2:
                continue

            msg = ChatMessage(
                username=username,
                text=text,
                color=self._get_color()
            )
            
            # Deduplicate and yield
            if not self.dedupe_buffer.is_duplicate(ChatLine(username=username, message=text)):
                self.dedupe_buffer.add(ChatLine(username=username, message=text))
                yield msg
                messages_yielded += 1
                if messages_yielded >= max_messages:
                    break
                
    async def summarize(self, transcript: str) -> str:
        """
        Generate a summary of a transcript chunk.
        
        Args:
            transcript: Transcript text to summarize
            
        Returns:
            Summarized text
        """
        prompt = self.prompt_template.build_checkpoint_prompt(transcript)
        
        log.info("Generating checkpoint summary")
        full_response = ""
        async for chunk in self.api_client.generate_chat(prompt, max_tokens=100):
            full_response += chunk
            
        return full_response.strip()
        
    async def extract_facts(self, summary: str) -> List[str]:
        """
        Extract key facts from a summary.
        
        Args:
            summary: The summary text
            
        Returns:
            List of fact strings
        """
        prompt = self.prompt_template.build_facts_prompt(summary)
        
        log.info("Extracting key facts from summary")
        full_response = ""
        async for chunk in self.api_client.generate_chat(prompt, max_tokens=100):
            full_response += chunk
            
        # Try to parse as JSON if the model followed instructions
        try:
            # Clean up potential markdown code blocks
            text = full_response.strip()
            if text.startswith("```json"):
                text = text[7:]
            if text.endswith("```"):
                text = text[:-3]
            
            data = json.loads(text.strip())
            if isinstance(data, list):
                return data
            if isinstance(data, dict):
                # Flatten dict values into a list of strings
                facts = []
                for val in data.values():
                    if isinstance(val, list):
                        facts.extend([str(v) for v in val])
                    else:
                        facts.append(str(val))
                return facts
        except Exception:
            # Fallback: just return lines
            return [l.strip("- ") for l in full_response.split("\n") if l.strip()]
        
        return []

    async def generate_burst(
        self,
        context: ChatContext,
        trigger: str,
        count: int = 5,
    ) -> AsyncIterator[ChatMessage]:
        """
        Generate a burst of rapid messages for hype moments.
        
        Args:
            context: Current context
            trigger: What triggered the burst
            count: Number of messages
        """
        log.info(f"Generating hype burst: {trigger}")
        context.intensity = "high"
        
        async for msg in self.generate(context, max_messages=count):
            yield msg
