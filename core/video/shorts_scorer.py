"""
LLM-powered shorts finder for reaction streamer channels.

Gives the LLM full transcripts (mic + desktop) with timestamps and asks it
to find the best viral moments — including non-linear edits, hooks, teasers,
and different short structures (cold open, buildup, compilation, cliffhanger).
"""

import json
import logging
import os
import re
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional

log = logging.getLogger(__name__)

# Gemini 2.5 Flash (full) — smart enough for structured editing decisions
SCORING_MODEL = "google/gemini-2.5-flash"
FALLBACK_MODEL = "google/gemini-2.5-flash-lite"

API_BASE = "https://openrouter.ai/api/v1"

# Duration constraints
MIN_SHORT_DURATION = 15.0   # seconds
MAX_SHORT_DURATION = 180.0  # seconds
MIN_SEGMENT_DURATION = 3.0  # minimum per-segment length


@dataclass
class ClipSegment:
    """A single segment within a short (supports non-contiguous editing)."""
    start: float
    end: float
    label: str  # "hook", "setup", "reaction", "payoff"
    focus_description: str = ""  # What's visually important in the desktop content

    def to_dict(self) -> Dict[str, Any]:
        return {
            "start": round(self.start, 3),
            "end": round(self.end, 3),
            "label": self.label,
            "focus_description": self.focus_description,
        }


@dataclass
class LLMScoredCandidate:
    """A viral short candidate found and scored by the LLM."""
    rank: int
    segments: List[ClipSegment]     # Non-contiguous segments that make up this short
    clip_start: float               # Earliest segment start (for seeking)
    clip_end: float                 # Latest segment end
    duration: float                 # Total playback duration (sum of segments)
    score: float                    # Composite score 0-100
    hook_score: int                 # 1-10: scroll-stopping power
    story_score: int                # 1-10: complete mini-story
    personality_score: int          # 1-10: shows why to follow creator
    replay_score: int               # 1-10: would rewatch or share
    curiosity_score: int            # 1-10: makes viewer need to see more
    structure: str                  # cold_open, buildup, hot_take, prediction, compilation, cliffhanger
    goal: str                       # viral, subscribe, funnel
    category: str                   # shocked, funny, hype, disagreement, wholesome, cringe, intense, rant
    title: str                      # YouTube Shorts title
    hook_text: str                  # What viewer sees/hears in first 2s
    caption_overlay: str            # Text overlay for first frame
    why: str                        # Why this edit would perform
    setup_text: str                 # What's happening in source content
    reaction_text: str              # Creator's reaction summary
    thumbnail_time: float           # Best frame for thumbnail

    def to_dict(self) -> Dict[str, Any]:
        return {
            "rank": self.rank,
            "segments": [s.to_dict() for s in self.segments],
            "clip_start": round(self.clip_start, 3),
            "clip_end": round(self.clip_end, 3),
            "duration": round(self.duration, 1),
            "score": self.score,
            "hook_score": self.hook_score,
            "story_score": self.story_score,
            "personality_score": self.personality_score,
            "replay_score": self.replay_score,
            "curiosity_score": self.curiosity_score,
            "structure": self.structure,
            "goal": self.goal,
            "category": self.category,
            "title": self.title,
            "hook_text": self.hook_text,
            "caption_overlay": self.caption_overlay,
            "why": self.why,
            "setup_text": self.setup_text,
            "reaction_text": self.reaction_text,
            "thumbnail_time": round(self.thumbnail_time, 3),
        }


def _get_api_token() -> Optional[str]:
    """Read API token from environment or .env file."""
    token = os.environ.get("LRE_API__TOKEN")
    if token:
        return token

    # Try reading .env file from project root
    for env_path in [".env", "../.env"]:
        try:
            with open(env_path, "r") as f:
                for line in f:
                    line = line.strip()
                    if line.startswith("LRE_API__TOKEN="):
                        return line.split("=", 1)[1].strip()
        except FileNotFoundError:
            continue

    return None


def _build_full_analysis_prompt(
    mic_transcript: str,
    desktop_transcript: str,
    total_duration: float,
) -> str:
    """Build the LLM prompt to analyze the entire video for viral moments."""

    prompt = f"""You are a professional YouTube Shorts editor for a reaction streamer channel.

CONTEXT: A {total_duration:.0f}-second reaction video. Two audio tracks below — the creator's mic and the desktop audio (the content they're reacting to). Timestamps are on every word.

=== CREATOR MIC TRANSCRIPT ===
{mic_transcript[:8000]}

=== DESKTOP AUDIO TRANSCRIPT ===
{desktop_transcript[:8000]}

TASK: Find the 5 best moments to turn into YouTube Shorts. Each short is made of SEGMENTS — continuous time ranges cut from the source video and stitched together.

CRITICAL SEGMENT RULES:
- Each segment is a CONTINUOUS CLIP: {{"start": 120.0, "end": 145.0}} means play from 2:00 to 2:25 (25 seconds of video).
- MINIMUM segment length: {MIN_SEGMENT_DURATION:.0f} seconds. No tiny 1-second clips.
- Total duration (sum of all segment lengths) MUST be between {MIN_SHORT_DURATION:.0f} and {MAX_SHORT_DURATION:.0f} seconds.
- Most shorts should be 20-50 seconds. Vary the lengths — include some shorter (~20s) and some longer (~60-90s).
- You can use 1 segment (one continuous clip) or multiple segments (non-contiguous edit).

EXAMPLE of a good 30-second short with 2 segments:
{{"segments": [{{"start": 85.0, "end": 100.0, "label": "setup", "focus_description": "video playing"}}, {{"start": 142.0, "end": 157.0, "label": "reaction", "focus_description": "creator reacting"}}]}}
This plays 15s of setup then jumps to 15s of reaction = 30s total.

EXAMPLE of a good 25-second short with 1 segment:
{{"segments": [{{"start": 300.0, "end": 325.0, "label": "full", "focus_description": "discussion on screen"}}]}}
This plays a single 25-second continuous clip.

SHORT STRUCTURES:
- Cold Open: Start with 3-5s of explosive reaction, then cut to setup, then back to full reaction.
- Buildup: Content plays, tension, then creator reacts. Classic.
- Hot Take: Creator rants or gives strong opinion. Pure personality.
- Compilation: 2-3 quick reaction clips stitched together.
- Cliffhanger: Setup + start of reaction, cut before payoff. Drives to full video.

FOR EACH SHORT, RETURN THIS EXACT JSON:
{{
  "segments": [
    {{"start": <float>, "end": <float>, "label": "hook|setup|reaction|payoff|full", "focus_description": "<what is on the desktop screen>"}}
  ],
  "structure": "cold_open|buildup|hot_take|prediction|compilation|cliffhanger",
  "goal": "viral|subscribe|funnel",
  "scores": {{"hook": <1-10>, "story": <1-10>, "personality": <1-10>, "replay": <1-10>, "curiosity_gap": <1-10>}},
  "category": "shocked|funny|hype|disagreement|wholesome|cringe|intense|rant",
  "title": "<YouTube Shorts title>",
  "hook_text": "<what viewer hears/sees in first 2 seconds>",
  "caption_overlay": "<text overlay for first frame>",
  "why": "<1-2 sentences: why this edit works>",
  "setup_summary": "<what is happening in the source content>",
  "reaction_summary": "<the creator reaction>"
}}

REQUIREMENTS:
1. Return EXACTLY 5 shorts as a JSON array.
2. Every short MUST have segments totaling at least {MIN_SHORT_DURATION:.0f} seconds. Verify: sum of (end - start) for each segment >= {MIN_SHORT_DURATION:.0f}.
3. Vary the lengths: some ~20s, some ~35-45s, some longer ~60-90s. NOT all the same.
4. Every short needs a strong hook in the first 2 seconds of audio.
5. Include at least one "viral", one "subscribe", and one "funnel" goal type.
6. Each segment "end" minus "start" must be >= {MIN_SEGMENT_DURATION:.0f} seconds.

Respond with ONLY the JSON array. No markdown fences, no explanation, no extra text."""

    return prompt


def _clean_llm_json(raw: str) -> str:
    """Clean common LLM JSON output issues."""
    cleaned = raw.strip()
    # Strip markdown code fences
    if cleaned.startswith("```"):
        first_newline = cleaned.find("\n")
        if first_newline > 0:
            cleaned = cleaned[first_newline + 1:]
        if cleaned.rstrip().endswith("```"):
            cleaned = cleaned.rstrip()[:-3]
        cleaned = cleaned.strip()
    # Remove trailing commas before } or ]
    cleaned = re.sub(r',\s*([}\]])', r'\1', cleaned)
    # Remove BOM / zero-width chars
    cleaned = cleaned.lstrip('\ufeff')
    return cleaned


def _validate_and_fix_segments(
    segments: List[ClipSegment],
    total_video_duration: float,
) -> List[ClipSegment]:
    """
    Validate segments and fix common LLM errors:
    - Remove segments where end <= start
    - Expand tiny segments (< MIN_SEGMENT_DURATION) to at least that
    - Clamp to video bounds
    """
    fixed: List[ClipSegment] = []
    for seg in segments:
        if seg.end <= seg.start:
            continue

        seg.start = max(0.0, seg.start)
        seg.end = min(total_video_duration, seg.end)

        dur = seg.end - seg.start
        if dur < MIN_SEGMENT_DURATION:
            needed = MIN_SEGMENT_DURATION - dur
            seg.end = min(total_video_duration, seg.end + needed)
            dur = seg.end - seg.start
            if dur < MIN_SEGMENT_DURATION:
                seg.start = max(0.0, seg.start - (MIN_SEGMENT_DURATION - dur))

        if seg.end - seg.start >= MIN_SEGMENT_DURATION:
            fixed.append(seg)

    return fixed


def find_viral_moments_with_llm(
    mic_transcript: str,
    desktop_transcript: str,
    total_duration: float,
) -> Optional[List[LLMScoredCandidate]]:
    """
    Use LLM to analyze the entire video and find viral short moments.

    Returns:
        List of LLMScoredCandidate, or None if LLM analysis fails
    """
    token = _get_api_token()
    if not token or token == "your_openrouter_api_key_here":
        log.warning("No API token configured — skipping LLM analysis")
        return None

    prompt = _build_full_analysis_prompt(mic_transcript, desktop_transcript, total_duration)

    log.info("Calling LLM for full video analysis (%.0fs duration)...", total_duration)

    import httpx

    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://livereactioneditor.com",
        "X-Title": "LiveReactionEditor",
    }

    payload = {
        "model": SCORING_MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 6000,
        "temperature": 0.4,
        "response_format": {"type": "json_object"},
    }

    for model in [SCORING_MODEL, FALLBACK_MODEL]:
        payload["model"] = model
        try:
            log.info("Trying model: %s", model)
            resp = httpx.post(
                f"{API_BASE}/chat/completions",
                headers=headers,
                json=payload,
                timeout=120.0,
            )

            if resp.status_code != 200:
                log.warning("LLM returned %d: %s", resp.status_code, resp.text[:300])
                continue

            data = resp.json()
            content = data["choices"][0]["message"]["content"]

            cleaned = _clean_llm_json(content)
            parsed = json.loads(cleaned)

            # Handle both direct array and wrapped object
            if isinstance(parsed, list):
                scored_list = parsed
            elif isinstance(parsed, dict):
                for key in ["candidates", "results", "moments", "shorts"]:
                    if key in parsed and isinstance(parsed[key], list):
                        scored_list = parsed[key]
                        break
                else:
                    # Maybe it's a single object with segments
                    if "segments" in parsed:
                        scored_list = [parsed]
                    else:
                        scored_list = []
            else:
                log.warning("Unexpected LLM response format: %s", type(parsed))
                continue

            if not scored_list:
                log.warning("LLM returned empty list for model %s", model)
                continue

            log.info("LLM returned %d raw candidates from %s", len(scored_list), model)

            # Convert to LLMScoredCandidate objects
            results: List[LLMScoredCandidate] = []
            for i, item in enumerate(scored_list):
                scores = item.get("scores", {})

                hook = scores.get("hook", 5)
                story = scores.get("story", 5)
                personality = scores.get("personality", 5)
                replay = scores.get("replay", 5)
                curiosity = scores.get("curiosity_gap", scores.get("curiosity", 5))

                composite = (
                    hook * 0.30
                    + story * 0.20
                    + personality * 0.20
                    + replay * 0.15
                    + curiosity * 0.15
                ) * 10

                # Parse segments
                raw_segments = item.get("segments", [])
                segments: List[ClipSegment] = []
                for seg in raw_segments:
                    segments.append(ClipSegment(
                        start=float(seg.get("start", 0)),
                        end=float(seg.get("end", 0)),
                        label=seg.get("label", ""),
                        focus_description=seg.get("focus_description", ""),
                    ))

                # If no segments, fall back to clip_start/clip_end
                if not segments:
                    s = float(item.get("clip_start", 0))
                    e = float(item.get("clip_end", s + 30))
                    segments = [ClipSegment(start=s, end=e, label="full")]

                # Validate and fix segments
                segments = _validate_and_fix_segments(segments, total_duration)
                if not segments:
                    log.warning("  Candidate %d: all segments invalid, skipping", i)
                    continue

                clip_start = min(s.start for s in segments)
                clip_end = max(s.end for s in segments)
                duration = round(sum(s.end - s.start for s in segments), 1)

                log.info("  Candidate %d: %d segs, %.1fs total, title='%s'",
                         i, len(segments), duration, item.get("title", "")[:50])

                results.append(LLMScoredCandidate(
                    rank=0,
                    segments=segments,
                    clip_start=clip_start,
                    clip_end=clip_end,
                    duration=duration,
                    score=round(composite, 1),
                    hook_score=hook,
                    story_score=story,
                    personality_score=personality,
                    replay_score=replay,
                    curiosity_score=curiosity,
                    structure=item.get("structure", "buildup"),
                    goal=item.get("goal", "viral"),
                    category=item.get("category", "reaction"),
                    title=item.get("title", ""),
                    hook_text=item.get("hook_text", ""),
                    caption_overlay=item.get("caption_overlay", ""),
                    why=item.get("why", ""),
                    setup_text=item.get("setup_summary", ""),
                    reaction_text=item.get("reaction_summary", ""),
                    thumbnail_time=clip_start,
                ))

            # Filter out shorts under minimum duration
            before_count = len(results)
            results = [c for c in results if c.duration >= MIN_SHORT_DURATION]
            if len(results) < before_count:
                log.info("Filtered out %d shorts under %.0fs",
                         before_count - len(results), MIN_SHORT_DURATION)

            # Cap at max duration
            for c in results:
                if c.duration > MAX_SHORT_DURATION:
                    log.info("  Capping short '%s' from %.1fs to %.0fs",
                             c.title[:30], c.duration, MAX_SHORT_DURATION)

            if not results:
                log.warning("All candidates from %s were under %.0fs — trying next model",
                           model, MIN_SHORT_DURATION)
                continue

            # Sort by score and assign ranks
            results.sort(key=lambda c: c.score, reverse=True)
            for i, c in enumerate(results):
                c.rank = i + 1

            log.info("LLM found %d valid shorts (%.0fs+ each) via %s",
                     len(results), MIN_SHORT_DURATION, model)
            return results

        except json.JSONDecodeError as e:
            log.warning("Failed to parse LLM JSON from %s: %s", model, e)
            # Log first 500 chars of raw response for debugging
            if 'content' in dir():
                log.warning("Raw response start: %s", content[:500])
            continue
        except Exception as e:
            log.warning("LLM analysis failed with %s: %s", model, e)
            continue

    log.warning("All LLM models failed — falling back to energy-only detection")
    return None
