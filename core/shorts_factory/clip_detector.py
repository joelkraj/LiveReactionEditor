"""
Clip detector for Shorts Factory.

Correlates hotkey markers with audio-detected segments to find
individual reaction shorts within a continuous scrolling session.

Smart trimming logic:
  - Start: max(F1, desktop_audio_start) — trims dead air before content plays
  - End: min(F2, desktop_audio_end + 2s) — keeps desktop payoff after reaction ends
  - Desktop audio is the primary boundary signal
  - Voice activity identifies reaction segments within clips
  - Clips without meaningful content (<5s) are auto-skipped
"""

import logging
from typing import List, Dict, Any, Optional, Tuple

from .audio_detector import (
    find_voice_segments,
    find_desktop_segments,
    compute_segment_energy,
)
from .hotkey_logger import parse_marker_pairs, load_markers

log = logging.getLogger(__name__)

# Clip constraints
MIN_CLIP_DURATION = 5.0    # seconds — shorter = probably skipped
MAX_CLIP_DURATION = 180.0  # seconds — cap for safety
DESKTOP_END_PAD = 2.0      # seconds — keep desktop audio after it fades
START_PAD = 0.5            # seconds — small pad before content starts
START_MARKER_ADVANCE = 0.5  # seconds — extra trim after start hotkey press
END_MARKER_MAX_TRIM = 1.0   # seconds — max trim before end hotkey if no mic activity found


def _overlaps(seg_start: float, seg_end: float, win_start: float, win_end: float) -> bool:
    """Check if two time ranges overlap."""
    return seg_start < win_end and seg_end > win_start


def _find_desktop_in_range(
    desktop_segs: List[Tuple[float, float]],
    start: float,
    end: float,
) -> Optional[Tuple[float, float]]:
    """
    Find the desktop audio boundaries within a time range.
    Returns (earliest_desktop_start, latest_desktop_end) or None.
    """
    overlapping = [
        (max(s, start), min(e, end))
        for s, e in desktop_segs
        if _overlaps(s, e, start, end)
    ]
    if not overlapping:
        return None
    earliest = min(s for s, _ in overlapping)
    latest = max(e for _, e in overlapping)
    return (earliest, latest)


def _find_voice_in_range(
    voice_segs: List[Tuple[float, float]],
    start: float,
    end: float,
) -> List[Tuple[float, float]]:
    """Find all voice segments within a time range."""
    return [
        (max(s, start), min(e, end))
        for s, e in voice_segs
        if _overlaps(s, e, start, end)
    ]


def detect_clips(
    mic_rms: List[float],
    desktop_rms: List[float],
    markers: List[Dict[str, Any]],
    total_duration: float,
    fps: int = 30,
    recording_start_offset: float = 0.0,
) -> List[Dict[str, Any]]:
    """
    Detect individual reaction clips from a scrolling session.

    Uses hotkey markers as rough boundaries, refines with desktop audio
    detection, and scores based on voice energy + structure.

    Returns list of clip dicts ready for SFDatabase.add_clips().
    """
    log.info("Detecting clips: %.1fs session, %d markers", total_duration, len(markers))

    # 1. Find audio segments
    voice_segs = find_voice_segments(mic_rms, fps=fps)
    desktop_segs = find_desktop_segments(desktop_rms, fps=fps)
    log.info("Found %d voice segments, %d desktop segments", len(voice_segs), len(desktop_segs))

    # 2. Parse hotkey marker pairs and apply recording offset
    marker_pairs = parse_marker_pairs(markers)
    # Adjust all marker times by subtracting the recording start offset
    # This aligns hotkey time with video time (0s = recording start)
    if recording_start_offset > 0:
        for pair in marker_pairs:
            if pair["start"] is not None:
                pair["start"] = max(0, pair["start"] - recording_start_offset)
            if pair["end"] is not None:
                pair["end"] = max(0, pair["end"] - recording_start_offset)
        log.info("Applied recording offset: %.1fs", recording_start_offset)
    log.info("Parsed %d marker pairs", len(marker_pairs))

    clips: List[Dict[str, Any]] = []

    # 3. Process marked regions
    used_desktop_segs = set()  # Track which desktop segments are already claimed

    for pair in marker_pairs:
        f1_time = pair["start"] + START_MARKER_ADVANCE
        f2_time = pair.get("end")

        # Safety: don't advance past the end marker
        if f2_time is not None and f1_time >= f2_time:
            f1_time = pair["start"]

        # Smart end trim: cut at last mic activity before end hotkey,
        # or at most END_MARKER_MAX_TRIM seconds before hotkey if no mic found.
        # This avoids capturing the video loop that happens just before the
        # creator hits the end hotkey.
        if f2_time is not None:
            # Find the last voice segment that ends before the end hotkey
            last_voice_end = None
            for vs, ve in voice_segs:
                if vs >= f1_time and ve <= f2_time:
                    last_voice_end = ve
                elif vs >= f1_time and vs < f2_time and ve > f2_time:
                    # Voice overlaps the end marker — use the marker time
                    last_voice_end = f2_time

            if last_voice_end is not None and last_voice_end < f2_time:
                # Trim to exactly where voice stops — no pad (avoids video loop)
                f2_time = last_voice_end
                log.debug("End trimmed to last voice at %.1fs", f2_time)
            else:
                # No voice activity found before marker — trim at most 1s
                f2_time = max(f1_time + MIN_CLIP_DURATION,
                              f2_time - END_MARKER_MAX_TRIM)
                log.debug("End trimmed by %.1fs (no voice near end)", END_MARKER_MAX_TRIM)

        # Define search window: F1 to F2 (or F1 + 3min if no F2)
        win_start = f1_time
        win_end = f2_time if f2_time is not None else min(f1_time + MAX_CLIP_DURATION, total_duration)

        # Find desktop audio within this window
        desktop_range = _find_desktop_in_range(desktop_segs, win_start, win_end)

        if desktop_range:
            desk_start, desk_end = desktop_range
            # Smart start: trim gap between hotkey and desktop audio starting
            clip_start = max(desk_start - START_PAD, 0)
            # Smart end: keep desktop payoff
            clip_end = min(desk_end + DESKTOP_END_PAD, total_duration)

            # If F2 exists, hard-cap at trimmed F2 time (no padding added back)
            if f2_time is not None:
                clip_end = min(clip_end, f2_time)

            # Mark these desktop segments as used
            for i, (s, e) in enumerate(desktop_segs):
                if _overlaps(s, e, clip_start, clip_end):
                    used_desktop_segs.add(i)
        else:
            # No desktop audio found — use hotkey times directly
            clip_start = f1_time
            clip_end = f2_time if f2_time is not None else min(f1_time + 30.0, total_duration)

        duration = clip_end - clip_start
        if duration < MIN_CLIP_DURATION:
            log.debug("Skipping short clip at %.1fs (%.1fs < %.1fs)",
                      clip_start, duration, MIN_CLIP_DURATION)
            continue
        if duration > MAX_CLIP_DURATION:
            clip_end = clip_start + MAX_CLIP_DURATION
            duration = MAX_CLIP_DURATION

        # Voice activity within clip
        voice_in_clip = _find_voice_in_range(voice_segs, clip_start, clip_end)
        voice_dur = sum(e - s for s, e in voice_in_clip)

        # Energy scores
        voice_energy = compute_segment_energy(mic_rms, clip_start, clip_end, fps)
        desktop_energy = compute_segment_energy(desktop_rms, clip_start, clip_end, fps)

        # Score: marked clips get base boost
        score = _score_clip(
            duration=duration,
            voice_dur=voice_dur,
            voice_energy=voice_energy,
            desktop_energy=desktop_energy,
            is_marked=True,
            has_end_marker=f2_time is not None,
        )

        clips.append({
            "clip_start": round(clip_start, 3),
            "clip_end": round(clip_end, 3),
            "duration": round(duration, 1),
            "score": round(score, 2),
            "marker_type": "marked",
            "platform": pair.get("platform", ""),
            "voice_energy": round(voice_energy, 6),
            "desktop_energy": round(desktop_energy, 6),
        })

    # 4. Auto-detect unmarked clips from remaining desktop segments
    for i, (desk_start, desk_end) in enumerate(desktop_segs):
        if i in used_desktop_segs:
            continue

        clip_start = max(desk_start - START_PAD, 0)
        clip_end = min(desk_end + DESKTOP_END_PAD, total_duration)
        duration = clip_end - clip_start

        if duration < MIN_CLIP_DURATION:
            continue
        if duration > MAX_CLIP_DURATION:
            clip_end = clip_start + MAX_CLIP_DURATION
            duration = MAX_CLIP_DURATION

        # Check for voice activity — no voice = probably just scrolling past
        voice_in_clip = _find_voice_in_range(voice_segs, clip_start, clip_end)
        voice_dur = sum(e - s for s, e in voice_in_clip)

        # Skip if no meaningful voice reaction
        if voice_dur < 2.0:
            log.debug("Skipping auto clip at %.1fs — voice only %.1fs", clip_start, voice_dur)
            continue

        voice_energy = compute_segment_energy(mic_rms, clip_start, clip_end, fps)
        desktop_energy = compute_segment_energy(desktop_rms, clip_start, clip_end, fps)

        score = _score_clip(
            duration=duration,
            voice_dur=voice_dur,
            voice_energy=voice_energy,
            desktop_energy=desktop_energy,
            is_marked=False,
            has_end_marker=False,
        )

        clips.append({
            "clip_start": round(clip_start, 3),
            "clip_end": round(clip_end, 3),
            "duration": round(duration, 1),
            "score": round(score, 2),
            "marker_type": "auto",
            "platform": "",
            "voice_energy": round(voice_energy, 6),
            "desktop_energy": round(desktop_energy, 6),
        })

    # Sort by time
    clips.sort(key=lambda c: c["clip_start"])

    log.info("Detected %d clips (%d marked, %d auto)",
             len(clips),
             sum(1 for c in clips if c["marker_type"] == "marked"),
             sum(1 for c in clips if c["marker_type"] == "auto"))
    return clips


def _score_clip(
    duration: float,
    voice_dur: float,
    voice_energy: float,
    desktop_energy: float,
    is_marked: bool,
    has_end_marker: bool,
) -> float:
    """
    Score a clip for quality ranking.

    Factors:
      - Marker boost (marked > unmarked, end marker > no end)
      - Voice ratio (more talking = better reaction)
      - Voice energy (louder = more energetic)
      - Duration sweet spot (15-60s ideal for shorts)
    """
    # Base score from marker type
    if is_marked and has_end_marker:
        base = 0.40  # Both F1 and F2
    elif is_marked:
        base = 0.30  # F1 only
    else:
        base = 0.15  # Auto-detected

    # Voice ratio (0-1): what fraction of clip has voice
    voice_ratio = min(voice_dur / max(duration, 1.0), 1.0)
    voice_score = voice_ratio * 0.25

    # Voice energy (0-1): normalize RMS
    energy_score = min(voice_energy / 0.05, 1.0) * 0.20

    # Duration sweet spot: peak at 20-45s, fall off outside
    if 15.0 <= duration <= 60.0:
        dur_score = 0.15
    elif 10.0 <= duration <= 90.0:
        dur_score = 0.10
    else:
        dur_score = 0.05

    return base + voice_score + energy_score + dur_score
