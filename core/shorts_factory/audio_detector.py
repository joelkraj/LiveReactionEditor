"""
Audio detection for Shorts Factory.

Extracts per-frame RMS timelines from mic and desktop audio tracks,
then identifies:
  - Voice activity segments (mic speaking)
  - Desktop audio segments (content playing)
  - Silence gaps (nothing playing — scrolling/skipping)

These are used by clip_detector.py to find clip boundaries.
"""

import math
import struct
import subprocess
import logging
from typing import List, Tuple, Optional

log = logging.getLogger(__name__)

_FPS = 30
_SAMPLE_RATE = 16000


# ---------------------------------------------------------------------------
# RMS extraction
# ---------------------------------------------------------------------------

def extract_rms_timeline(
    video_path: str,
    track_index: int,
    fps: int = _FPS,
) -> List[float]:
    """
    Extract per-frame RMS values from an audio track.

    Returns a list of RMS values (0.0-1.0), one per frame.
    """
    samples_per_frame = _SAMPLE_RATE // fps
    bytes_per_frame = samples_per_frame * 2  # 16-bit

    cmd = [
        "ffmpeg", "-y", "-i", video_path,
        "-map", f"0:a:{track_index}",
        "-ac", "1", "-ar", str(_SAMPLE_RATE),
        "-f", "s16le", "-"
    ]

    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except FileNotFoundError:
        log.error("ffmpeg not found in PATH")
        return []

    rms_values: List[float] = []
    while True:
        chunk = proc.stdout.read(bytes_per_frame)
        if not chunk:
            break
        count = len(chunk) // 2
        if count == 0:
            break
        samples = struct.unpack(f"<{count}h", chunk[:count * 2])
        sum_sq = sum(s * s for s in samples)
        rms = math.sqrt(sum_sq / count) / 32768.0
        rms_values.append(rms)

    proc.wait()

    if proc.returncode != 0:
        log.error("ffmpeg failed for track %d (exit code %d)", track_index, proc.returncode)
        return []

    if not rms_values:
        log.error("No RMS data extracted from track %d", track_index)
        return []

    log.info("Extracted %d RMS frames from track %d (%.1fs @ %dfps)",
             len(rms_values), track_index, len(rms_values) / fps, fps)
    return rms_values


# ---------------------------------------------------------------------------
# Segment detection
# ---------------------------------------------------------------------------

def _db_to_linear(db: float) -> float:
    return 10 ** (db / 20.0)


def find_active_segments(
    rms: List[float],
    threshold_db: float = -35.0,
    min_duration_s: float = 1.0,
    debounce_s: float = 0.5,
    fps: int = _FPS,
) -> List[Tuple[float, float]]:
    """
    Find contiguous segments where RMS exceeds threshold.

    Returns list of (start_sec, end_sec) tuples.
    """
    threshold = _db_to_linear(threshold_db)
    min_frames = int(min_duration_s * fps)
    debounce_frames = int(debounce_s * fps)

    n = len(rms)
    if n == 0:
        return []

    # Binary: is each frame active?
    active = [v >= threshold for v in rms]

    # Debounce: bridge small gaps
    segments: List[Tuple[int, int]] = []
    in_seg = False
    start = 0
    gap_count = 0

    for i in range(n):
        if active[i]:
            if not in_seg:
                start = i
                in_seg = True
            gap_count = 0
        else:
            if in_seg:
                gap_count += 1
                if gap_count >= debounce_frames:
                    end = i - gap_count + 1
                    if (end - start) >= min_frames:
                        segments.append((start, end))
                    in_seg = False
                    gap_count = 0

    # Close trailing segment
    if in_seg:
        end = n
        if (end - start) >= min_frames:
            segments.append((start, end))

    # Convert to seconds
    return [(s / fps, e / fps) for s, e in segments]


def find_voice_segments(
    mic_rms: List[float],
    threshold_db: float = -40.0,
    min_duration_s: float = 1.5,
    debounce_s: float = 1.0,
    fps: int = _FPS,
) -> List[Tuple[float, float]]:
    """
    Find segments where the creator is speaking.

    Uses a lower threshold and longer debounce than desktop detection
    because speech has more natural pauses.
    """
    return find_active_segments(
        mic_rms,
        threshold_db=threshold_db,
        min_duration_s=min_duration_s,
        debounce_s=debounce_s,
        fps=fps,
    )


def find_desktop_segments(
    desktop_rms: List[float],
    threshold_db: float = -35.0,
    min_duration_s: float = 2.0,
    debounce_s: float = 0.8,
    fps: int = _FPS,
) -> List[Tuple[float, float]]:
    """
    Find segments where desktop content (a short) is playing.

    Desktop audio is the primary signal for where shorts actually
    start and stop. Longer debounce bridges brief pauses in content.
    """
    return find_active_segments(
        desktop_rms,
        threshold_db=threshold_db,
        min_duration_s=min_duration_s,
        debounce_s=debounce_s,
        fps=fps,
    )


def compute_segment_energy(
    rms: List[float],
    start_sec: float,
    end_sec: float,
    fps: int = _FPS,
) -> float:
    """Compute average RMS energy for a time range."""
    sf = int(start_sec * fps)
    ef = min(int(end_sec * fps), len(rms))
    if ef <= sf:
        return 0.0
    return sum(rms[sf:ef]) / (ef - sf)
