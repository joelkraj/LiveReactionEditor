"""
AI Content Classifier — transcribe content and classify via LLM.

Pipeline:
  1. Extract mic audio from content video
  2. Transcribe via faster-whisper (word-level)
  3. Send transcript + frames + audio to Gemini (or OpenRouter fallback)
  4. Parse structured classification: topic, energy, virality, tags, time_sensitive

Uses BodaAIClient (Gemini-first, OpenRouter-fallback).
"""

from __future__ import annotations

import base64
import glob
import json
import logging
import os
import shutil
import subprocess
import tempfile
from typing import Any, Dict, List, Optional, Tuple

from core.ai_client import get_client, get_models

log = logging.getLogger(__name__)

# Model pulled from centralized config (core.config → ai_client)
DEFAULT_MODEL = get_models().get("multimodal", "gemini-3-flash-preview")
MAX_TRANSCRIPT_CHARS = 3000  # truncate transcript sent to LLM

# ---------------------------------------------------------------------------
# Classification prompts — shorts use vision+audio, longform uses vision+transcript
# ---------------------------------------------------------------------------

CLASSIFICATION_PROMPT_SHORT = """You are a content classifier for a YouTube reaction channel.

You are given VIDEO FRAMES and RAW AUDIO from a short-form reaction video.
The audio is a mix of the creator's mic and the desktop audio they are reacting to.

IMPORTANT: You are classifying WHAT THE CREATOR IS REACTING TO, not what they are doing.
If someone is reacting to a funny/cringe video (even if it's a gaming meme), classify as "cringe" or "comedy", NOT "gaming".
If someone is playing a game, that's "gaming". If they're reacting to someone else's content, use the topic of that content.

Analyze EVERYTHING:
- READ any on-screen text: Reddit posts, tweets, memes, headlines, captions, Discord messages
- LISTEN to the creator's tone, energy, laughter, shock
- LISTEN to the background audio: music genre, sound effects, dialogue, viral clips
- LOOK at what's on screen: gameplay, social media posts, news articles, videos

Return ONLY valid JSON (no markdown, no code fences):

{{
  "topic": "<one of: gaming, drama, sports, political, finance, comedy, cringe, wholesome, music, news, other>",
  "energy": <1-5 integer, 1=calm commentary, 5=screaming/explosive>,
  "virality": <1-10 integer, based on hook strength, emotional peaks, shareability>,
  "tags": ["tag1", "tag2", ...up to 10 relevant tags],
  "time_sensitive": <true if about a current event that loses value, false otherwise>,
  "summary": "<1-2 sentence summary of what the creator is reacting to and their reaction>",
  "on_screen_text": "<any important text visible on screen, e.g. Reddit title, tweet, headline. Empty string if none>"
}}

Content type: short
Duration: {duration:.0f} seconds"""

CLASSIFICATION_PROMPT_LONGFORM = """You are a content classifier for a YouTube reaction channel.

You are given VIDEO FRAMES and a TRANSCRIPT from a long-form reaction video.
The transcript is from the creator's microphone.

IMPORTANT: You are classifying WHAT THE CREATOR IS REACTING TO, not what they are doing.
If someone is reacting to a funny/cringe video (even if it's a gaming meme), classify as "cringe" or "comedy", NOT "gaming".
If someone is playing a game, that's "gaming". If they're reacting to someone else's content, use the topic of that content.

Analyze EVERYTHING:
- READ any on-screen text visible in the frames: titles, comments, headlines
- Analyze the TRANSCRIPT for topic, energy, key moments
- LOOK at what's on screen: gameplay, videos, articles, social media

Return ONLY valid JSON (no markdown, no code fences):

{{
  "topic": "<one of: gaming, drama, sports, political, finance, comedy, cringe, wholesome, music, news, other>",
  "energy": <1-5 integer, 1=calm commentary, 5=screaming/explosive>,
  "virality": <1-10 integer, based on hook strength, emotional peaks, shareability>,
  "tags": ["tag1", "tag2", ...up to 10 relevant tags],
  "time_sensitive": <true if about a current event that loses value, false otherwise>,
  "summary": "<1-2 sentence summary of the content>",
  "on_screen_text": "<any important text visible on screen. Empty string if none>"
}}

Content type: longform
Duration: {duration:.0f} seconds

Transcript (first {max_chars} chars):
{transcript}"""


# ---------------------------------------------------------------------------
# Media extraction helpers
# ---------------------------------------------------------------------------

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


def _extract_frames(
    video_path: str,
    count: int = 5,
    width: int = 768,
) -> List[str]:
    """Extract evenly-spaced frames from a video as base64 JPEGs.

    Uses smart selection: frame 0 is from the first 1-2 seconds (catches
    title cards / Reddit post headers), remaining frames are evenly spaced.
    Frames are resized to `width` px wide (keeping aspect ratio).

    Returns list of base64-encoded JPEG strings.
    """
    tmp_dir = tempfile.mkdtemp(prefix="lre_frames_")
    try:
        # Probe duration
        probe_cmd = [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "csv=p=0", video_path,
        ]
        probe = subprocess.run(probe_cmd, capture_output=True, timeout=30)
        duration = float(probe.stdout.decode().strip() or "0")
        if duration <= 0:
            log.warning("Could not probe duration for frame extraction")
            return []

        # Build timestamp list: first frame early (1s), rest evenly spaced
        timestamps = [min(1.0, duration * 0.05)]  # early frame for title cards
        if count > 1:
            step = duration / (count - 1)
            for i in range(1, count):
                timestamps.append(min(step * i, duration - 0.1))

        # Extract each frame
        frames_b64: List[str] = []
        for idx, ts in enumerate(timestamps):
            out_path = os.path.join(tmp_dir, f"frame_{idx:02d}.jpg")
            cmd = [
                "ffmpeg", "-y",
                "-ss", f"{ts:.2f}",
                "-i", video_path,
                "-vframes", "1",
                "-vf", f"scale={width}:-1",
                "-q:v", "4",  # decent JPEG quality
                out_path,
            ]
            result = subprocess.run(cmd, capture_output=True, timeout=30)
            if result.returncode == 0 and os.path.exists(out_path):
                with open(out_path, "rb") as f:
                    frames_b64.append(base64.b64encode(f.read()).decode("ascii"))

        log.info("Extracted %d frames from %s", len(frames_b64),
                 os.path.basename(video_path))
        return frames_b64

    except Exception as e:
        log.error("Frame extraction failed: %s", e)
        return []
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def _extract_audio_base64(
    video_path: str,
    track: int = 0,
) -> List[Tuple[str, str]]:
    """Extract the mixed audio track as base64-encoded WAV for OpenRouter input_audio.

    Exported videos from the editor and Shorts Factory have a single mixed
    audio track (mic + desktop already merged). We send that single track
    to Gemini — it can distinguish creator voice from desktop audio in
    a mixed track without needing separate tracks.

    Args:
        video_path: Path to the video file.
        track: Audio track index (default 0 = the mixed track).

    Returns:
        List with one (base64_data, format) tuple, or empty list on failure.
    """
    tmp_path = tempfile.mktemp(suffix="_audio.wav")
    try:
        cmd = [
            "ffmpeg", "-y",
            "-i", video_path,
            "-map", f"0:a:{track}",
            "-ac", "1", "-ar", "16000",
            "-t", "90",  # cap at 90s for safety
            "-f", "wav", tmp_path,
        ]
        result = subprocess.run(cmd, capture_output=True, timeout=120)
        if result.returncode == 0 and os.path.exists(tmp_path):
            with open(tmp_path, "rb") as f:
                b64 = base64.b64encode(f.read()).decode("ascii")
            log.info("Extracted audio (%d KB base64)", len(b64) // 1024)
            return [(b64, "wav")]
        else:
            log.warning("Audio extraction failed for %s", os.path.basename(video_path))
            return []
    except Exception as e:
        log.warning("Audio extraction error: %s", e)
        return []
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass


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
    api_token: str = "",
    model: str = DEFAULT_MODEL,
    max_tokens: int = 500,
    images: Optional[List[str]] = None,
    audio_clips: Optional[List[Tuple[str, str]]] = None,
    task: str = "multimodal",
    caller: Optional[str] = None,
) -> Optional[str]:
    """Unified LLM call via BodaAIClient (Gemini-first, OpenRouter-fallback).

    Args:
        prompt: Text prompt.
        api_token: Ignored (kept for backward compat). Keys come from env.
        model: Ignored (task-based routing picks the model).
        max_tokens: Max output tokens.
        images: Optional list of base64-encoded JPEG strings.
        audio_clips: Optional list of (base64_data, format) tuples for audio.
        task: BodaAIClient task type ('strategy', 'multimodal', 'routine').
        caller: Label for usage logging.
    """
    client = get_client()
    if images or audio_clips:
        log.info("Multimodal LLM call: %d images, %d audio clips",
                 len(images or []), len(audio_clips or []))
    return client.chat(
        task=task,
        prompt=prompt,
        images=images,
        audio=audio_clips,
        max_tokens=max_tokens,
        caller=caller or "classifier",
    )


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

    # Ensure on_screen_text is a string
    data["on_screen_text"] = str(data.get("on_screen_text", ""))

    return data


def _get_research_context(file_name: str) -> Optional[Dict[str, Any]]:
    """Look up research candidate context from a reaction filename.

    If the file matches {candidate_id}_reaction.mp4, queries the DB for
    the original video's topic, tags, and reaction angle. This context
    is injected into the classification prompt for better accuracy.
    """
    from .scanner import extract_candidate_id

    cid = extract_candidate_id(file_name)
    if not cid:
        return None

    try:
        from .db import CMDatabase
        import glob as _glob
        # Find lre.db — try common locations
        for candidate_path in [
            os.path.join(os.getcwd(), "lre.db"),
            os.path.expanduser("~/Videos/ContentBot/lre.db"),
        ]:
            if os.path.isfile(candidate_path):
                db = CMDatabase(candidate_path)
                candidate = db.get_research_candidate(cid)
                if candidate:
                    ctx = {
                        "candidate_id": cid,
                        "source_title": candidate.get("source_title", ""),
                        "source_channel": candidate.get("source_channel", ""),
                        "source_url": candidate.get("source_url", ""),
                        "platform": candidate.get("platform", ""),
                    }
                    # Include Gemini brief fields if available
                    brief = candidate.get("gemini_brief") or {}
                    if isinstance(brief, str):
                        try:
                            brief = json.loads(brief)
                        except (json.JSONDecodeError, TypeError):
                            brief = {}
                    if brief:
                        ctx["reaction_angle"] = brief.get("reaction_angle", "")
                        ctx["suggested_tags"] = brief.get("tags", [])
                    log.info("Found research context for %s: %s",
                             cid, ctx.get("source_title", "")[:50])
                    return ctx
                break
    except Exception as e:
        log.debug("Research context lookup failed: %s", e)
    return None


def classify_content(
    video_path: str,
    content_type: str = "short",
    duration: float = 0.0,
    mic_track: int = 0,
    whisper_model: str = "base",
    api_token: Optional[str] = None,
    llm_model: str = DEFAULT_MODEL,
) -> Optional[Dict[str, Any]]:
    """Hybrid multimodal classification pipeline.

    Shorts (≤90s): raw audio (mic + desktop) + video frames → LLM
    Longform (>90s): Whisper transcript + video frames → LLM

    Returns dict with keys: topic, energy, virality, tags, time_sensitive,
    summary, on_screen_text, transcript, _frames, _audio_clips.
    Returns None on failure.
    """
    fname = os.path.basename(video_path)
    is_short = content_type == "short"

    # Check for research candidate context (auto-crediting)
    research_context = _get_research_context(fname)

    # Step 1: Extract video frames (both paths)
    log.info("Extracting frames from %s", fname)
    frames = _extract_frames(video_path, count=5, width=768)

    # Step 2: Branch by content type
    transcript = None
    audio_clips: List[Tuple[str, str]] = []

    if is_short:
        # Shorts: extract mixed audio track (skip Whisper)
        log.info("Short detected — extracting raw audio for %s", fname)
        audio_clips = _extract_audio_base64(video_path)
        if not audio_clips and not frames:
            log.warning("No audio or frames extracted — skipping %s", fname)
            return None
        prompt = CLASSIFICATION_PROMPT_SHORT.format(duration=duration)
    else:
        # Longform: transcribe with Whisper (skip raw audio)
        log.info("Longform detected — transcribing %s", fname)
        transcript = transcribe_content(video_path, mic_track, whisper_model)
        if not transcript and not frames:
            log.warning("No transcript or frames — skipping %s", fname)
            return None
        truncated = (transcript or "")[:MAX_TRANSCRIPT_CHARS]
        prompt = CLASSIFICATION_PROMPT_LONGFORM.format(
            duration=duration,
            max_chars=MAX_TRANSCRIPT_CHARS,
            transcript=truncated,
        )

    # Inject research context if available (helps LLM classify accurately)
    if research_context:
        rc_lines = ["\n\nRESEARCH CONTEXT (this is a reaction to a known source video):"]
        rc_lines.append(f"Source: \"{research_context.get('source_title', '')}\"")
        rc_lines.append(f"Channel: {research_context.get('source_channel', '')}")
        rc_lines.append(f"Platform: {research_context.get('platform', '')}")
        if research_context.get("reaction_angle"):
            rc_lines.append(f"Planned angle: {research_context['reaction_angle']}")
        if research_context.get("suggested_tags"):
            rc_lines.append(f"Suggested tags: {', '.join(research_context['suggested_tags'])}")
        prompt += "\n".join(rc_lines)

    # Step 3: Call LLM with multimodal content
    raw = _call_llm(
        prompt,
        images=frames if frames else None,
        audio_clips=audio_clips if audio_clips else None,
        caller="classifier",
    )
    if not raw:
        return None

    # Step 4: Parse
    classification = _parse_classification(raw)
    if not classification:
        return None

    # Attach extras for downstream use (metadata generation)
    classification["transcript"] = transcript or ""
    classification["_frames"] = frames  # reused by metadata generator
    classification["_audio_clips"] = audio_clips  # reused by metadata generator

    log.info("Classified %s: topic=%s energy=%d virality=%d on_screen_text=%s",
             fname,
             classification["topic"],
             classification["energy"],
             classification["virality"],
             (classification.get("on_screen_text") or "")[:60])

    return classification
