"""
Face-zoom engine for Shorts Factory.

Generates a random zoom schedule timed with speech for retention:
  - At least 3 zoom bursts per short
  - Aggressive zoom at the start (first 2-3s) for hook / retention
  - Additional zooms placed on random speech moments throughout
  - Each zoom is instant on/off (1.0 or 1.2), no smoothing

Uses crop-based zoom (not zoompan) to avoid FPS/timing issues.
The compositor builds per-segment FFmpeg crop expressions from the
zoom schedule — lightweight, no re-encoding overhead.
"""

from __future__ import annotations

import logging
import random
from typing import Any, Dict, List, Tuple

log = logging.getLogger(__name__)

# Defaults
DEFAULT_ZOOM_FACTOR = 1.35
DEFAULT_ZOOM_DURATION = 1.5   # seconds each zoom burst lasts
MIN_ZOOMS_PER_CLIP = 3
RETENTION_WINDOW = 2.5        # first N seconds get guaranteed zoom
MIN_GAP_BETWEEN_ZOOMS = 2.0   # minimum seconds between zoom starts


def generate_zoom_schedule(
    words: List[Dict[str, Any]],
    clip_duration: float,
    fps: int = 30,
    min_zooms: int = MIN_ZOOMS_PER_CLIP,
    zoom_factor: float = DEFAULT_ZOOM_FACTOR,
    zoom_duration: float = DEFAULT_ZOOM_DURATION,
) -> List[float]:
    """
    Build per-frame zoom values from Whisper word timestamps.

    Strategy:
      1. **Retention hook** — zoom on the first speech within the first
         RETENTION_WINDOW seconds.  If there's no speech that early,
         zoom anyway starting at frame 0.
      2. **Body zooms** — pick random speech words spread through the
         rest of the clip so total zoom count >= *min_zooms*.
      3. Each zoom lasts *zoom_duration* seconds (instant on/off).

    Args:
        words: [{word, start, end}, ...] with times relative to clip start (0-based).
        clip_duration: Total clip length in seconds.
        fps: Frames per second.
        min_zooms: Minimum number of zoom bursts.
        zoom_factor: Multiplier when zoomed in.
        zoom_duration: Duration of each zoom burst in seconds.

    Returns:
        Per-frame zoom values (1.0 or zoom_factor).
    """
    n_frames = max(1, int(clip_duration * fps))
    zooms = [1.0] * n_frames
    zoom_frames = int(zoom_duration * fps)

    # Collect speech anchor points (word midpoints, clip-relative)
    anchors = []
    for w in words:
        mid = (w["start"] + w["end"]) / 2.0
        if 0 <= mid < clip_duration:
            anchors.append(mid)

    # ---- 1. Retention hook: first speech in the opening seconds ----
    selected_starts: List[float] = []
    retention_anchors = [a for a in anchors if a < RETENTION_WINDOW]
    if retention_anchors:
        selected_starts.append(max(0, retention_anchors[0] - 0.1))
    else:
        # No early speech — zoom at the very start anyway
        selected_starts.append(0.0)

    # ---- 2. Pick additional speech moments spread through clip ----
    remaining = [a for a in anchors if a >= RETENTION_WINDOW]
    random.shuffle(remaining)

    # How many more do we need?
    needed = max(0, min_zooms - len(selected_starts))

    # Also add extra zooms for longer clips (roughly 1 per 5s beyond the first 5s)
    extra = max(0, int((clip_duration - 5.0) / 5.0))
    needed = max(needed, needed + extra)

    for anchor in remaining:
        if needed <= 0:
            break
        too_close = any(abs(anchor - s) < MIN_GAP_BETWEEN_ZOOMS for s in selected_starts)
        if not too_close:
            selected_starts.append(anchor)
            needed -= 1

    # If we still don't have enough zooms (very short clip or few words),
    # distribute evenly through the clip
    if len(selected_starts) < min_zooms:
        gap = clip_duration / (min_zooms + 1)
        for i in range(1, min_zooms + 1):
            t = gap * i
            too_close = any(abs(t - s) < MIN_GAP_BETWEEN_ZOOMS for s in selected_starts)
            if not too_close:
                selected_starts.append(t)

    # ---- 3. Stamp zoom bursts into the frame array ----
    for start_sec in selected_starts:
        f_start = max(0, int(start_sec * fps))
        f_end = min(n_frames, f_start + zoom_frames)
        for f in range(f_start, f_end):
            zooms[f] = zoom_factor

    zoom_count = len(selected_starts)
    zoomed_frames = sum(1 for z in zooms if z > 1.0)
    log.info(
        "Zoom schedule: %d bursts across %.1fs clip (%d/%d frames zoomed, %.0f%%)",
        zoom_count, clip_duration, zoomed_frames, n_frames,
        100 * zoomed_frames / max(n_frames, 1),
    )
    return zooms


def generate_zoom_schedule_no_speech(
    clip_duration: float,
    fps: int = 30,
    min_zooms: int = MIN_ZOOMS_PER_CLIP,
    zoom_factor: float = DEFAULT_ZOOM_FACTOR,
    zoom_duration: float = DEFAULT_ZOOM_DURATION,
) -> List[float]:
    """Fallback: place zoom bursts at evenly-spaced random offsets when
    no word timestamps are available."""
    n_frames = max(1, int(clip_duration * fps))
    zooms = [1.0] * n_frames
    zoom_frames = int(zoom_duration * fps)

    # Always zoom at the start for retention
    starts = [0.0]

    # Distribute remaining zooms
    count = max(min_zooms, int(clip_duration / 5.0))
    gap = clip_duration / (count + 1)
    for i in range(1, count + 1):
        t = gap * i + random.uniform(-0.3, 0.3)
        t = max(0, min(t, clip_duration - zoom_duration))
        starts.append(t)

    for start_sec in starts:
        f_start = max(0, int(start_sec * fps))
        f_end = min(n_frames, f_start + zoom_frames)
        for f in range(f_start, f_end):
            zooms[f] = zoom_factor

    log.info("Zoom schedule (no speech): %d bursts across %.1fs clip", len(starts), clip_duration)
    return zooms


def generate_zoom_enable_expr(
    zoom_values: List[float],
    fps: int = 30,
) -> str:
    """
    Generate an FFmpeg overlay ``enable`` expression from per-frame zoom data.

    Extracts time ranges where zoom > 1.0 and builds a sum of
    ``between(t, start_sec, end_sec)`` terms.  The overlay filter
    shows the zoomed webcam stream whenever this evaluates to > 0.

    Returns e.g.:
      ``between(t\\,0.0\\,0.5)+between(t\\,3.0\\,3.5)+between(t\\,10.0\\,10.5)``

    Uses escaped commas (``\\,``) for filter_complex compatibility
    (enable expressions are NOT single-quoted).
    """
    if not zoom_values:
        return None

    # Find contiguous zoomed ranges
    ranges: List[Tuple[float, float]] = []
    in_zoom = False
    start_sec = 0.0

    for i, z in enumerate(zoom_values):
        if z > 1.0 and not in_zoom:
            start_sec = i / fps
            in_zoom = True
        elif z <= 1.0 and in_zoom:
            end_sec = i / fps
            ranges.append((start_sec, end_sec))
            in_zoom = False

    # Close final range if still zoomed at end
    if in_zoom:
        ranges.append((start_sec, len(zoom_values) / fps))

    if not ranges:
        return None

    # Plain commas — the compositor wraps the enable value in single quotes,
    # which protect commas from the filter_complex parser.  The expression
    # evaluator needs real commas, not backslash-escaped ones.
    terms = [f"between(t,{s:.3f},{e:.3f})" for s, e in ranges]

    log.info("Zoom overlay: %d time ranges", len(ranges))
    return "+".join(terms)
