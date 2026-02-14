"""
Metadata Generator — generate platform-specific upload metadata via LLM.

Takes a classified content item (with transcript + classification) and
generates YouTube-ready metadata: titles, description, tags, pinned comment.

Uses BodaAIClient via classifier._call_llm wrapper.
"""

from __future__ import annotations

import json
import logging
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .classifier import _call_llm, DEFAULT_MODEL

log = logging.getLogger(__name__)

METADATA_PROMPT_LONGFORM = """You are a YouTube metadata expert for a reaction channel operation.

You are given VIDEO FRAMES and a TRANSCRIPT from a long-form reaction video.
Use the visual context from the frames AND the transcript to generate accurate metadata.
READ any on-screen text visible in the frames (Reddit posts, tweets, headlines, etc.).

Generate upload-ready metadata. Return ONLY valid JSON (no markdown, no code fences):

{{
  "title_clickbait": "<attention-grabbing, curiosity-driven title, max 100 chars>",
  "title_descriptive": "<clear, searchable, SEO-friendly title, max 100 chars>",
  "title_balanced": "<mix of clickbait + descriptive, max 100 chars>",
  "description": "<200-300 word YouTube description with SEO keywords, relevant hashtags at end>",
  "tags": ["tag1", "tag2", ...up to 20 relevant YouTube tags],
  "pinned_comment": "<engaging comment to pin, drives discussion, max 200 chars>",
  "category": "<YouTube category: Entertainment, Gaming, News & Politics, Education, Comedy, Sports, People & Blogs>",
  "thumbnail_visual_prompt": "<DALL-E/Flux image generation prompt for the background scene. Dramatic, colorful, emotional. NO text, NO faces. Just environment/vibe. Max 200 chars>",
  "thumbnail_expression": "<the single best facial expression for the thumbnail: shocked, laughing, disgusted, angry, crying, scared, excited, confused>",
  "thumbnail_text": "<1-4 bold words for the thumbnail overlay text. ALL CAPS. Max 25 chars. E.g. 'NO WAY', 'CAUGHT', 'THEY DID WHAT?!'>"
}}

Content type: longform ({duration:.0f} seconds)
Topic: {topic}
Energy: {energy}/5
Virality: {virality}/10
AI Tags: {ai_tags}
Summary: {summary}
On-screen text: {on_screen_text}

Transcript (first 2000 chars):
{transcript}"""

METADATA_PROMPT_SHORT = """You are a YouTube metadata expert for a SHORTS reaction channel.

You are given VIDEO FRAMES and RAW AUDIO from a short-form reaction video.
The audio is a mix of the creator's mic and the desktop audio they are reacting to.
Use ALL available context: what you SEE in the frames, what you HEAR in the audio.
READ any on-screen text (Reddit posts, tweets, memes, headlines, captions).

IMPORTANT: You are REACTING to content, not creating it. Do not hallucinate details.

Return ONLY valid JSON (no markdown, no code fences):

{{
  "title_clickbait": "<shock/curiosity title, max 60 chars>",
  "title_descriptive": "<simple description of what's being reacted to, max 60 chars>",
  "title_balanced": "<mix of both, max 60 chars>",
  "description": "<1-2 sentence description of the reaction content. VERY brief - no hallucinated details.>",
  "tags": ["tag1", "tag2", ...up to 20 relevant YouTube tags for shorts],
  "pinned_comment": "<quick engaging question, max 100 chars>",
  "category": "Entertainment",
  "thumbnail_visual_prompt": "<DALL-E/Flux prompt for background scene. Dramatic, colorful. NO text, NO faces. Max 200 chars>",
  "thumbnail_expression": "<best face expression: shocked, laughing, disgusted, angry, crying, scared, excited, confused>",
  "thumbnail_text": "<1-4 bold words, ALL CAPS, max 25 chars. E.g. 'NO WAY', 'CAUGHT'>"
}}

Content type: short ({duration:.0f} seconds)
Topic: {topic}
Energy: {energy}/5
Virality: {virality}/10
AI Tags: {ai_tags}
Summary: {summary}
On-screen text: {on_screen_text}

REMEMBER: This is a REACTION video. Keep descriptions brief and accurate to what you see and hear."""


def generate_metadata(
    content_type: str,
    duration: float,
    classification: Dict[str, Any],
    transcript: str,
    api_token: Optional[str] = None,
    llm_model: str = DEFAULT_MODEL,
    frames: Optional[List[str]] = None,
    audio_clips: Optional[List[Tuple[str, str]]] = None,
    file_name: str = "",
) -> Optional[Dict[str, Any]]:
    """Generate YouTube upload metadata from classification + multimodal context.

    Args:
        content_type: 'longform' or 'short'
        duration: Duration in seconds
        classification: Dict from classifier (topic, energy, virality, tags, summary)
        transcript: Full transcript text
        api_token: OpenRouter API key (falls back to env var)
        llm_model: LLM model to use
        frames: Optional list of base64-encoded JPEG frames from classifier
        audio_clips: Optional list of (base64_data, format) tuples for shorts
        file_name: Original filename (used for research candidate auto-crediting)

    Returns:
        Dict with title variants, description, tags, pinned_comment, category.
        None on failure.
    """
    on_screen_text = classification.get("on_screen_text", "")

    # Build prompt - use different templates for shorts vs longform
    if content_type == "short":
        prompt_template = METADATA_PROMPT_SHORT
    else:
        prompt_template = METADATA_PROMPT_LONGFORM

    truncated_transcript = (transcript or "")[:2000] if content_type != "short" else ""

    prompt = prompt_template.format(
        duration=duration,
        topic=classification.get("topic", "unknown"),
        energy=classification.get("energy", 3),
        virality=classification.get("virality", 5),
        ai_tags=", ".join(classification.get("tags", [])),
        summary=classification.get("summary", "No summary available"),
        on_screen_text=on_screen_text or "(none detected)",
        transcript=truncated_transcript,
    )

    # Call LLM with multimodal content (reuse frames/audio from classification)
    raw = _call_llm(
        prompt, max_tokens=1000,
        images=frames if frames else None,
        audio_clips=audio_clips if audio_clips else None,
        caller="metadata",
    )
    if not raw:
        return None

    # Parse JSON
    metadata = _parse_metadata(raw)
    if not metadata:
        return None

    # Auto-credit source video if this is a research reaction
    if file_name:
        metadata = _inject_source_credit(metadata, file_name)

    log.info("Generated metadata: titles=[%s / %s / %s], %d tags",
             metadata.get("title_clickbait", "")[:30],
             metadata.get("title_descriptive", "")[:30],
             metadata.get("title_balanced", "")[:30],
             len(metadata.get("tags", [])))

    return metadata


def _inject_source_credit(
    metadata: Dict[str, Any], file_name: str
) -> Dict[str, Any]:
    """Append source video credit to description if file is a research reaction."""
    from .scanner import extract_candidate_id

    cid = extract_candidate_id(file_name)
    if not cid:
        return metadata

    try:
        from .db import CMDatabase
        import os as _os

        for db_path in [
            _os.path.join(_os.getcwd(), "lre.db"),
            _os.path.expanduser("~/Videos/ContentBot/lre.db"),
        ]:
            if _os.path.isfile(db_path):
                db = CMDatabase(db_path)
                candidate = db.get_research_candidate(cid)
                if candidate and candidate.get("source_url"):
                    source_url = candidate["source_url"]
                    source_title = candidate.get("source_title", "Original Video")
                    source_channel = candidate.get("source_channel", "")

                    credit = f"\n\n📺 Original Video: {source_title}"
                    if source_channel:
                        credit += f" by {source_channel}"
                    credit += f"\n🔗 {source_url}"

                    desc = metadata.get("description", "")
                    metadata["description"] = desc + credit
                    metadata["_source_url"] = source_url
                    metadata["_source_candidate_id"] = cid
                    log.info("Auto-credited source: %s", source_url)
                break
    except Exception as e:
        log.debug("Source credit injection failed: %s", e)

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


def sanitize_filename(title: str, max_length: int = 80) -> str:
    """Convert a title string into a filesystem-safe filename.

    - Strips emojis and special unicode
    - Replaces illegal filename chars with nothing
    - Collapses whitespace to single spaces, then trims
    - Caps at max_length chars
    """
    # Remove emojis and non-ASCII symbols
    clean = title.encode("ascii", "ignore").decode("ascii")
    # Remove characters illegal in Windows/Mac/Linux filenames
    clean = re.sub(r'[<>:"/\\|?*]', "", clean)
    # Remove leading/trailing dots and spaces
    clean = clean.strip(". ")
    # Collapse multiple spaces
    clean = re.sub(r"\s+", " ", clean).strip()
    # Truncate
    if len(clean) > max_length:
        clean = clean[:max_length].rstrip(". ")
    return clean or "Untitled"


def rename_content_file(
    file_path: str,
    metadata: Dict[str, Any],
    title_strategy: str = "balanced",
) -> Optional[str]:
    """Rename a content file to match its metadata title.

    Args:
        file_path: Current absolute path to the file.
        metadata: Metadata dict with title variants.
        title_strategy: Which title variant to use for the filename.

    Returns:
        New file path if renamed, None if skipped or failed.
    """
    src = Path(file_path)
    if not src.exists():
        log.warning("Cannot rename — file not found: %s", file_path)
        return None

    title = pick_best_title(metadata, title_strategy)
    safe_name = sanitize_filename(title)
    ext = src.suffix  # e.g. .mp4

    new_name = f"{safe_name}{ext}"
    new_path = src.parent / new_name

    # Skip if already named correctly
    if new_path == src:
        return None

    # Handle collision — append a short numeric suffix
    counter = 1
    while new_path.exists() and new_path != src:
        new_name = f"{safe_name} ({counter}){ext}"
        new_path = src.parent / new_name
        counter += 1

    try:
        src.rename(new_path)
        log.info("Renamed: %s -> %s", src.name, new_path.name)
        return str(new_path)
    except OSError as e:
        log.error("Failed to rename %s -> %s: %s", src.name, new_path.name, e)
        return None
