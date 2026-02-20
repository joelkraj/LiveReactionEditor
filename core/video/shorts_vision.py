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

# Model pulled from centralized config (core.config → ai_client)
from core.ai_client import get_models
VISION_MODEL = get_models().get("multimodal", "gemini-3-flash-preview")


def _extract_frame_base64(video_path: str, timestamp: float, max_width: int = 720) -> Optional[str]:
    """Extract a single frame at timestamp and return as base64 JPEG."""
    tmp_path = tempfile.mktemp(suffix=".jpg")
    try:
        cmd = [
            "ffmpeg", "-y",
            "-ss", str(timestamp),
            "-i", video_path,
            "-vframes", "1",
            # Crop right half (desktop) then scale.
            # crop=w:h:x:y -> width=iw/2, height=ih, x=iw/2, y=0
            # This ensures we get the right half regardless of resolution (assuming 32:9 or similar side-by-side).
            "-vf", f"crop=iw/2:ih:iw/2:0,scale={max_width}:-1",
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

The source image is the DESKTOP CAPTURE (right half of the screen). This shows what the streamer is watching.

YOUR JOB: Find the VIDEO CONTENT (not browser UI) and provide crop coordinates.

CRITICAL RULES:
1. If you see a BROWSER with a VIDEO PLAYER (YouTube, TikTok, etc.), crop ONLY to the video player area
2. IGNORE browser tabs, address bar, YouTube header/sidebar, analytics pages
3. Look for the ACTUAL VIDEO being played - usually has moving content, faces, or gameplay
4. The video player typically has a 16:9 or 9:16 aspect ratio with black bars on sides
5. Be VERTICAL (taller than wide) - aim for 9:16 ratio

COMMON MISTAKES TO AVOID:
- Do NOT crop to YouTube Studio analytics/dashboard pages
- Do NOT include browser tabs or toolbars
- Do NOT include YouTube comments or sidebar
- ONLY the video player content matters

Return coordinates that tightly frame just the video content.
"""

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
    log.info("[Vision Pass] Extracted %d frames, batching requests (5 candidates per batch)...", total_frames)

    # Batch processing: process 5 candidates at a time
    BATCH_SIZE = 5
    all_results = []
    
    candidate_indices = sorted(frames.keys())
    
    for batch_start in range(0, len(candidate_indices), BATCH_SIZE):
        batch_indices = candidate_indices[batch_start:batch_start + BATCH_SIZE]
        batch_candidates = [candidates[i] for i in batch_indices if i < len(candidates)]
        batch_frames = {i: frames[i] for i in batch_indices}
        
        if not batch_candidates:
            continue
            
        log.info("[Vision Pass] Processing batch %d-%d (%d candidates)...", 
                 batch_start, batch_start + len(batch_candidates), len(batch_candidates))
        
        # Build prompt for this batch
        prompt = _build_vision_prompt(batch_candidates, video_width, video_height)

        # Collect frame base64 strings for this batch
        batch_frames_list: List[str] = []
        for i in batch_indices:
            candidate_frames = frames.get(i, [])
            batch_frames_list.extend(candidate_frames)

        log.info("[Vision Pass] Sending %d frames to vision LLM...", len(batch_frames_list))

        from core.ai_client import get_client
        client = get_client()

        try:
            content = client.chat(
                task="multimodal",
                prompt=prompt,
                images=batch_frames_list if batch_frames_list else None,
                max_tokens=4000,
                temperature=0.2,
                caller="shorts_vision",
            )
            if not content:
                log.warning("[Vision Pass] LLM returned empty response for batch")
                continue

            log.info("[Vision Pass] LLM response preview: %s", content[:200] if content else "empty")
            
            # Try to parse JSON - handle different formats from LLM
            parsed = None
            
            # Try direct parse first
            try:
                parsed = json.loads(content)
            except json.JSONDecodeError:
                # Try to extract JSON from markdown code block
                import re
                # Match content inside ```json ... ``` or just find []
                # First try to find the array boundaries more carefully
                content_clean = content.strip()
                if content_clean.startswith("```json"):
                    content_clean = content_clean[7:]
                if content_clean.endswith("```"):
                    content_clean = content_clean[:-3]
                content_clean = content_clean.strip()
                
                try:
                    parsed = json.loads(content_clean)
                except:
                    # Try finding array
                    start = content.find('[')
                    end = content.rfind(']')
                    if start != -1 and end > start:
                        try:
                            parsed = json.loads(content[start:end+1])
                        except:
                            parsed = None
                    else:
                        parsed = None
            
            if not parsed:
                log.warning("[Vision Pass] Could not parse LLM response")
                continue
                
            # Normalize format - LLM returns different structures
            batch_results = []
            
            # Case 1: Direct array of results
            if isinstance(parsed, list):
                for i, item in enumerate(parsed):
                    if isinstance(item, dict):
                        # Convert box_2d to desktop_crop format
                        box = item.get("box_2d", item.get("box_2d_top_bottom_left_right", [0, 0, 1920, 1080]))
                        if len(box) == 4:
                            x1, y1, x2, y2 = box
                            # Normalize to 0-1
                            crop = {
                                "x": x1 / 1920.0,
                                "y": y1 / 1080.0,
                                "w": (x2 - x1) / 1920.0,
                                "h": (y2 - y1) / 1080.0
                            }
                            batch_results.append({
                                "candidate_index": i,
                                "desktop_crop": crop,
                                "crop_reasoning": item.get("label", "detected")
                            })
            
            # Case 2: Wrapped in {"candidates": [...]}
            elif isinstance(parsed, dict):
                cand_list = parsed.get("candidates", [])
                for item in cand_list:
                    if isinstance(item, dict):
                        # Handle both box_2d and desktop_crop formats
                        if "box_2d" in item:
                            box = item["box_2d"]
                            if len(box) == 4:
                                x1, y1, x2, y2 = box
                                crop = {
                                    "x": x1 / 1920.0,
                                    "y": y1 / 1080.0,
                                    "w": (x2 - x1) / 1920.0,
                                    "h": (y2 - y1) / 1080.0
                                }
                                batch_results.append({
                                    "candidate_index": item.get("candidate_index", len(batch_results)),
                                    "desktop_crop": crop,
                                    "crop_reasoning": item.get("label", "detected")
                                })
                        elif "desktop_crop" in item:
                            batch_results.append(item)
            
            log.info("[Vision Pass] Got %d results for batch", len(batch_results))
            all_results.extend(batch_results)

        except json.JSONDecodeError as e:
            log.warning("[Vision Pass] JSON parse error: %s", e)
        except Exception as e:
            log.warning("[Vision Pass] Batch failed: %s", e)
    
    if not all_results:
        log.warning("[Vision Pass] No results from any batch")
        return None
        
    log.info("[Vision Pass] Total: got %d crop regions", len(all_results))
    return all_results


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

        enriched.append(cand)

    return enriched
