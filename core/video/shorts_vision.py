"""
Pass 2: Vision LLM — Analyze still frames to get smart desktop crop regions
and optionally refine short candidates.

For each candidate's segments, we:
1. Extract key still frames at segment midpoints
2. Send frames to a vision-capable LLM (Gemini Flash)
3. Get back: desktop crop region (what area to focus on for 9:16)
4. Optionally: refined titles, hooks, and scores

This enables intelligent vertical reframing — the LLM sees what's on screen
and recommends the most relevant area to crop for the 9:16 background.
"""

from __future__ import annotations

import base64
import json
import logging
import os
import subprocess
import tempfile
from typing import Any, Dict, List, Optional

log = logging.getLogger(__name__)

# Vision-capable models on OpenRouter
VISION_MODEL = "google/gemini-2.5-flash"
FALLBACK_VISION_MODEL = "google/gemini-2.5-flash-lite"

API_BASE = "https://openrouter.ai/api/v1"


def _get_api_token() -> Optional[str]:
    """Read API token from environment or .env file."""
    token = os.environ.get("LRE_API__TOKEN")
    if token:
        return token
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


def _extract_frame_base64(video_path: str, timestamp: float, max_width: int = 720) -> Optional[str]:
    """Extract a single frame at timestamp and return as base64 JPEG."""
    tmp_path = tempfile.mktemp(suffix=".jpg")
    try:
        cmd = [
            "ffmpeg", "-y",
            "-ss", str(timestamp),
            "-i", video_path,
            "-vframes", "1",
            "-vf", f"scale={max_width}:-1",
            "-q:v", "3",
            tmp_path,
        ]
        result = subprocess.run(cmd, capture_output=True, timeout=30)
        if result.returncode != 0:
            log.warning("Frame extraction failed at %.1fs", timestamp)
            return None

        with open(tmp_path, "rb") as f:
            return base64.b64encode(f.read()).decode("utf-8")
    except Exception as e:
        log.warning("Frame extraction error at %.1fs: %s", timestamp, e)
        return None
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass


def _build_vision_prompt(
    candidates: List[Dict[str, Any]],
    video_width: int,
    video_height: int,
) -> str:
    """Build the vision prompt for desktop crop region detection."""

    prompt = f"""You are a video editor optimizing reaction shorts for 9:16 vertical format (1080x1920).

The source video is {video_width}x{video_height} (16:9 landscape). I'm sending you still frames from key moments in each short candidate. The creator's webcam is overlaid on the source video (usually bottom-left or top-right corner).

For each frame, I need you to determine the BEST CROP REGION of the desktop/source content to show behind the webcam overlay.

LAYOUT: The final 9:16 video will have:
- Creator's webcam at the TOP ~35% of the frame
- Desktop content filling the FULL background (cropped to 9:16)

YOUR JOB: For each candidate, tell me the best rectangular area of the desktop content to crop to. The crop should:
1. Focus on the most visually important area (gameplay, video player, tweet, text, person's face, etc.)
2. Exclude the webcam overlay area when possible (it gets re-composited separately)
3. Be vertically oriented (taller than wide) since we need to fill 9:16
4. Consider that the top 35% will be covered by the webcam — so put the most important content in the CENTER and LOWER portions of the crop

The crop region should be specified as normalized coordinates (0.0 to 1.0) relative to the source video dimensions ({video_width}x{video_height}).

I have {len(candidates)} candidates. For each one I'll show 1-2 key frames.

Return a JSON object:
{{
  "candidates": [
    {{
      "candidate_index": 0,
      "desktop_crop": {{
        "x": <0.0-1.0 left edge>,
        "y": <0.0-1.0 top edge>,
        "w": <0.0-1.0 width fraction>,
        "h": <0.0-1.0 height fraction>
      }},
      "crop_reasoning": "brief explanation of what's in the crop area",
      "refined_title": "optional improved title if the frame gives you a better idea",
      "refined_hook_text": "optional improved hook if you see something specific on screen"
    }}
  ]
}}

IMPORTANT:
- The crop must maintain approximately 9:16 aspect ratio (w/h ≈ 0.5625)
- Keep the crop as large as possible to avoid too much upscaling
- If the desktop shows a centered video player, crop to just that player area
- If it's gameplay, crop to the action area
- If it's a social media post or text, center on that text"""

    return prompt


def _build_vision_messages(
    prompt: str,
    candidates: List[Dict[str, Any]],
    frames: Dict[int, List[str]],
) -> List[Dict[str, Any]]:
    """Build the multimodal message array with images."""
    content_parts: List[Dict[str, Any]] = [{"type": "text", "text": prompt}]

    for i, candidate in enumerate(candidates):
        candidate_frames = frames.get(i, [])
        if not candidate_frames:
            continue

        title = candidate.get("title", f"Candidate {i}")
        content_parts.append({
            "type": "text",
            "text": f"\n--- Candidate {i}: \"{title}\" ---",
        })

        for j, frame_b64 in enumerate(candidate_frames):
            content_parts.append({
                "type": "image_url",
                "image_url": {
                    "url": f"data:image/jpeg;base64,{frame_b64}",
                },
            })

    return [{"role": "user", "content": content_parts}]


def run_vision_pass(
    video_path: str,
    candidates: List[Dict[str, Any]],
    video_width: int = 1920,
    video_height: int = 1080,
) -> Optional[List[Dict[str, Any]]]:
    """
    Run Pass 2: Extract frames from each candidate, send to vision LLM,
    get back desktop crop regions and optional refinements.

    Args:
        video_path: Source video file
        candidates: List of candidate dicts (from Pass 1)
        video_width: Source video width
        video_height: Source video height

    Returns:
        List of {desktop_crop: {x,y,w,h}, crop_reasoning, refined_title, refined_hook_text}
        indexed by candidate position, or None if vision pass fails.
    """
    token = _get_api_token()
    if not token or token == "your_openrouter_api_key_here":
        log.warning("No API token — skipping vision pass")
        return None

    log.info("[Vision Pass] Extracting frames for %d candidates...", len(candidates))

    # Extract 1-2 key frames per candidate
    frames: Dict[int, List[str]] = {}
    for i, cand in enumerate(candidates):
        segments = cand.get("segments", [])
        if not segments:
            # Fallback to clip_start/clip_end midpoint
            mid = (cand.get("clip_start", 0) + cand.get("clip_end", 30)) / 2
            frame = _extract_frame_base64(video_path, mid)
            if frame:
                frames[i] = [frame]
            continue

        cand_frames: List[str] = []
        # Get frame from the first "reaction" or "hook" segment, plus midpoint of longest segment
        timestamps = []
        for seg in segments:
            mid = (seg["start"] + seg["end"]) / 2
            timestamps.append(mid)

        # Pick up to 2 timestamps (first + most important)
        if len(timestamps) > 2:
            timestamps = [timestamps[0], timestamps[len(timestamps) // 2]]
        elif len(timestamps) == 0:
            timestamps = [(cand.get("clip_start", 0) + cand.get("clip_end", 30)) / 2]

        for ts in timestamps[:2]:
            frame = _extract_frame_base64(video_path, ts)
            if frame:
                cand_frames.append(frame)

        if cand_frames:
            frames[i] = cand_frames

    if not frames:
        log.warning("[Vision Pass] No frames extracted — skipping")
        return None

    total_frames = sum(len(f) for f in frames.values())
    log.info("[Vision Pass] Extracted %d frames, sending to vision LLM...", total_frames)

    # Build prompt and messages
    prompt = _build_vision_prompt(candidates, video_width, video_height)
    messages = _build_vision_messages(prompt, candidates, frames)

    import httpx

    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://livereactioneditor.com",
        "X-Title": "LiveReactionEditor",
    }

    payload = {
        "model": VISION_MODEL,
        "messages": messages,
        "max_tokens": 2000,
        "temperature": 0.2,
        "response_format": {"type": "json_object"},
    }

    for model in [VISION_MODEL, FALLBACK_VISION_MODEL]:
        payload["model"] = model
        try:
            log.info("[Vision Pass] Trying model: %s", model)
            resp = httpx.post(
                f"{API_BASE}/chat/completions",
                headers=headers,
                json=payload,
                timeout=90.0,
            )

            if resp.status_code != 200:
                log.warning("[Vision Pass] LLM returned %d: %s", resp.status_code, resp.text[:200])
                continue

            data = resp.json()
            content = data["choices"][0]["message"]["content"]
            parsed = json.loads(content)

            # Extract results
            vision_results = parsed.get("candidates", [])
            if not vision_results:
                log.warning("[Vision Pass] No candidates in response")
                continue

            log.info("[Vision Pass] Got crop regions for %d candidates", len(vision_results))
            return vision_results

        except json.JSONDecodeError as e:
            log.warning("[Vision Pass] JSON parse error: %s", e)
            continue
        except Exception as e:
            log.warning("[Vision Pass] Failed with %s: %s", model, e)
            continue

    log.warning("[Vision Pass] All models failed — using default center crop")
    return None


def apply_vision_results(
    candidates: List[Dict[str, Any]],
    vision_results: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """
    Merge vision pass results back into candidate dicts.

    Adds desktop_crop to each candidate and optionally updates title/hook.
    """
    # Build lookup by candidate_index
    by_index = {}
    for vr in vision_results:
        idx = vr.get("candidate_index", -1)
        if idx >= 0:
            by_index[idx] = vr

    enriched = []
    for i, cand in enumerate(candidates):
        cand = dict(cand)  # Shallow copy

        vr = by_index.get(i)
        if vr:
            # Add desktop crop
            crop = vr.get("desktop_crop")
            if crop:
                cand["desktop_crop"] = crop
                log.info("  Candidate %d: crop=(%s) reason=%s",
                         i, crop, vr.get("crop_reasoning", "")[:60])

            # Apply refinements if provided and non-empty
            refined_title = vr.get("refined_title", "").strip()
            if refined_title and refined_title != cand.get("title", ""):
                cand["refined_title"] = refined_title

            refined_hook = vr.get("refined_hook_text", "").strip()
            if refined_hook and refined_hook != cand.get("hook_text", ""):
                cand["refined_hook_text"] = refined_hook

        enriched.append(cand)

    return enriched
