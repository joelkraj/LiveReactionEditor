"""
AI Content Classifier — transcribe content and classify via LLM.

Pipeline:
  1. Extract mic audio from content video
  2. Transcribe via faster-whisper (word-level)
  3. Send transcript summary to OpenRouter LLM
  4. Parse structured classification: topic, energy, virality, tags, time_sensitive

Uses the same OpenRouter endpoint and auth as the live chat system.
"""

from __future__ import annotations

import json
import logging
import os
import subprocess
import tempfile
from typing import Any, Dict, List, Optional

import httpx

log = logging.getLogger(__name__)

# LLM config — cheap + fast model for classification
DEFAULT_MODEL = "google/gemini-2.5-flash-lite"
OPENROUTER_BASE = "https://openrouter.ai/api/v1"
MAX_TRANSCRIPT_CHARS = 3000  # truncate transcript sent to LLM

CLASSIFICATION_PROMPT = """You are a content classifier for a YouTube reaction channel operation.

Analyze this transcript from a reaction video and return ONLY valid JSON (no markdown, no code fences):

{{
  "topic": "<one of: gaming, drama, sports, political, finance, comedy, cringe, wholesome, music, news, other>",
  "energy": <1-5 integer, 1=calm commentary, 5=screaming/explosive>,
  "virality": <1-10 integer, based on hook strength, emotional peaks, shareability>,
  "tags": ["tag1", "tag2", ...up to 10 relevant tags],
  "time_sensitive": <true if about a current event that loses value, false otherwise>,
  "summary": "<1-2 sentence summary of the content>"
}}

Content type: {content_type}
Duration: {duration:.0f} seconds

Transcript (first {max_chars} chars):
{transcript}"""


def _extract_full_audio(
    video_path: str,
    mic_track: int = 0,
    output_path: str = "",
) -> bool:
    """Extract the mic audio track to 16kHz mono WAV."""
    cmd = [
        "ffmpeg", "-y",
        "-i", video_path,
        "-map", f"0:a:{mic_track}",
        "-ac", "1", "-ar", "16000",
        "-f", "wav", output_path,
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, timeout=300)
        if result.returncode != 0:
            log.error("Audio extraction failed: %s",
                      result.stderr.decode(errors="replace")[:500])
        return result.returncode == 0
    except Exception as e:
        log.error("Audio extraction error: %s", e)
        return False


def transcribe_content(
    video_path: str,
    mic_track: int = 0,
    model_size: str = "base",
) -> Optional[str]:
    """Transcribe a video's mic track and return the full text.

    Returns plain text transcript or None on failure.
    """
    log.info("Transcribing content: %s", os.path.basename(video_path))

    tmp_path = tempfile.mktemp(suffix=".wav")
    try:
        if not _extract_full_audio(video_path, mic_track, tmp_path):
            return None

        from core.video.whisper_offline import _load_whisper_model

        model = _load_whisper_model(model_size)
        segments_iter, info = model.transcribe(
            tmp_path,
            word_timestamps=False,
            vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 500},
        )

        texts: List[str] = []
        for segment in segments_iter:
            text = segment.text.strip()
            if text:
                texts.append(text)

        full_text = " ".join(texts)
        log.info("Transcribed %d chars from %s", len(full_text), os.path.basename(video_path))
        return full_text

    except ImportError:
        log.error("faster-whisper not installed")
        return None
    except Exception as e:
        log.error("Transcription failed: %s", e)
        return None
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass


def _call_llm(
    prompt: str,
    api_token: str,
    model: str = DEFAULT_MODEL,
    max_tokens: int = 500,
) -> Optional[str]:
    """Make a synchronous OpenRouter API call. Returns the response text."""
    headers = {
        "Authorization": f"Bearer {api_token}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://livereactioneditor.com",
        "X-Title": "LiveReactionEditor-ContentManager",
    }

    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
        "temperature": 0.3,
    }

    try:
        with httpx.Client(timeout=60.0) as client:
            resp = client.post(
                f"{OPENROUTER_BASE}/chat/completions",
                headers=headers,
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()

            choices = data.get("choices", [])
            if not choices:
                log.error("LLM returned no choices")
                return None

            text = choices[0].get("message", {}).get("content", "")
            model_used = data.get("model", model)
            log.info("LLM response (%s): %d chars", model_used, len(text))
            return text

    except httpx.HTTPStatusError as e:
        log.error("LLM API error %d: %s", e.response.status_code,
                  e.response.text[:300])
        return None
    except Exception as e:
        log.error("LLM call failed: %s", e)
        return None


def _parse_classification(raw_text: str) -> Optional[Dict[str, Any]]:
    """Parse the LLM's JSON response into a classification dict."""
    # Strip markdown code fences if present
    text = raw_text.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        # Remove first and last lines (fences)
        lines = [l for l in lines if not l.strip().startswith("```")]
        text = "\n".join(lines).strip()

    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        log.error("Failed to parse classification JSON: %s", text[:200])
        return None

    # Validate required fields
    required = {"topic", "energy", "virality", "tags"}
    if not required.issubset(data.keys()):
        missing = required - set(data.keys())
        log.error("Classification missing fields: %s", missing)
        return None

    # Clamp values
    data["energy"] = max(1, min(5, int(data.get("energy", 3))))
    data["virality"] = max(1, min(10, int(data.get("virality", 5))))
    data["time_sensitive"] = bool(data.get("time_sensitive", False))

    if not isinstance(data.get("tags"), list):
        data["tags"] = []
    data["tags"] = data["tags"][:10]  # cap at 10

    return data


def classify_content(
    video_path: str,
    content_type: str = "short",
    duration: float = 0.0,
    mic_track: int = 0,
    whisper_model: str = "base",
    api_token: Optional[str] = None,
    llm_model: str = DEFAULT_MODEL,
) -> Optional[Dict[str, Any]]:
    """Full classification pipeline: transcribe → LLM classify.

    Returns dict with keys: topic, energy, virality, tags, time_sensitive,
    summary, transcript. Returns None on failure.
    """
    # Resolve API token
    if not api_token:
        api_token = os.environ.get("LRE_API__TOKEN", "")
    if not api_token:
        log.error("No OpenRouter API token configured")
        return None

    # Step 1: Transcribe
    transcript = transcribe_content(video_path, mic_track, whisper_model)
    if not transcript:
        log.warning("No transcript — skipping classification for %s",
                     os.path.basename(video_path))
        return None

    # Step 2: Build prompt
    truncated = transcript[:MAX_TRANSCRIPT_CHARS]
    prompt = CLASSIFICATION_PROMPT.format(
        content_type=content_type,
        duration=duration,
        max_chars=MAX_TRANSCRIPT_CHARS,
        transcript=truncated,
    )

    # Step 3: Call LLM
    raw = _call_llm(prompt, api_token, model=llm_model)
    if not raw:
        return None

    # Step 4: Parse
    classification = _parse_classification(raw)
    if not classification:
        return None

    # Attach transcript for storage
    classification["transcript"] = transcript

    log.info("Classified %s: topic=%s energy=%d virality=%d",
             os.path.basename(video_path),
             classification["topic"],
             classification["energy"],
             classification["virality"])

    return classification
