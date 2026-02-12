"""
Metadata Generator — generate platform-specific upload metadata via LLM.

Takes a classified content item (with transcript + classification) and
generates YouTube-ready metadata: titles, description, tags, pinned comment.

Uses the same OpenRouter endpoint as the classifier.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any, Dict, Optional

from .classifier import _call_llm, DEFAULT_MODEL

log = logging.getLogger(__name__)

METADATA_PROMPT = """You are a YouTube metadata expert for a reaction channel operation.

Generate upload-ready metadata for this video. Return ONLY valid JSON (no markdown, no code fences):

{{
  "title_clickbait": "<attention-grabbing, curiosity-driven title, max 100 chars>",
  "title_descriptive": "<clear, searchable, SEO-friendly title, max 100 chars>",
  "title_balanced": "<mix of clickbait + descriptive, max 100 chars>",
  "description": "<200-300 word YouTube description with SEO keywords, relevant hashtags at end>",
  "tags": ["tag1", "tag2", ...up to 20 relevant YouTube tags],
  "pinned_comment": "<engaging comment to pin, drives discussion, max 200 chars>",
  "category": "<YouTube category: Entertainment, Gaming, News & Politics, Education, Comedy, Sports, People & Blogs>"
}}

Content type: {content_type} ({duration:.0f} seconds)
Topic: {topic}
Energy: {energy}/5
Virality: {virality}/10
AI Tags: {ai_tags}
Summary: {summary}

Transcript (first 2000 chars):
{transcript}"""


def generate_metadata(
    content_type: str,
    duration: float,
    classification: Dict[str, Any],
    transcript: str,
    api_token: Optional[str] = None,
    llm_model: str = DEFAULT_MODEL,
) -> Optional[Dict[str, Any]]:
    """Generate YouTube upload metadata from classification + transcript.

    Args:
        content_type: 'longform' or 'short'
        duration: Duration in seconds
        classification: Dict from classifier (topic, energy, virality, tags, summary)
        transcript: Full transcript text
        api_token: OpenRouter API key (falls back to env var)
        llm_model: LLM model to use

    Returns:
        Dict with title variants, description, tags, pinned_comment, category.
        None on failure.
    """
    if not api_token:
        api_token = os.environ.get("LRE_API__TOKEN", "")
    if not api_token:
        log.error("No OpenRouter API token configured")
        return None

    # Build prompt
    truncated_transcript = transcript[:2000] if transcript else ""
    prompt = METADATA_PROMPT.format(
        content_type=content_type,
        duration=duration,
        topic=classification.get("topic", "unknown"),
        energy=classification.get("energy", 3),
        virality=classification.get("virality", 5),
        ai_tags=", ".join(classification.get("tags", [])),
        summary=classification.get("summary", "No summary available"),
        transcript=truncated_transcript,
    )

    # Call LLM (higher token limit for description)
    raw = _call_llm(prompt, api_token, model=llm_model, max_tokens=1000)
    if not raw:
        return None

    # Parse JSON
    metadata = _parse_metadata(raw)
    if not metadata:
        return None

    log.info("Generated metadata: titles=[%s / %s / %s], %d tags",
             metadata.get("title_clickbait", "")[:30],
             metadata.get("title_descriptive", "")[:30],
             metadata.get("title_balanced", "")[:30],
             len(metadata.get("tags", [])))

    return metadata


def _parse_metadata(raw_text: str) -> Optional[Dict[str, Any]]:
    """Parse the LLM's JSON response into a metadata dict."""
    text = raw_text.strip()

    # Strip markdown code fences if present
    if text.startswith("```"):
        lines = text.split("\n")
        lines = [l for l in lines if not l.strip().startswith("```")]
        text = "\n".join(lines).strip()

    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        log.error("Failed to parse metadata JSON: %s", text[:200])
        return None

    # Validate required fields
    required = {"title_clickbait", "title_descriptive", "title_balanced",
                "description", "tags"}
    if not required.issubset(data.keys()):
        missing = required - set(data.keys())
        log.error("Metadata missing fields: %s", missing)
        return None

    # Ensure tags is a list, capped at 20
    if not isinstance(data.get("tags"), list):
        data["tags"] = []
    data["tags"] = data["tags"][:20]

    # Ensure strings
    for key in ("title_clickbait", "title_descriptive", "title_balanced",
                "description", "pinned_comment", "category"):
        if key not in data:
            data[key] = ""
        data[key] = str(data[key])

    # Truncate titles to 100 chars (YouTube limit)
    for key in ("title_clickbait", "title_descriptive", "title_balanced"):
        data[key] = data[key][:100]

    return data


def pick_best_title(metadata: Dict[str, Any], strategy: str = "balanced") -> str:
    """Select a title from the generated variants.

    Args:
        metadata: Metadata dict from generate_metadata()
        strategy: 'clickbait', 'descriptive', or 'balanced'

    Returns:
        Selected title string.
    """
    key = f"title_{strategy}"
    return metadata.get(key, metadata.get("title_balanced", "Untitled"))
