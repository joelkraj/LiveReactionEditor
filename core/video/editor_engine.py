"""
Editor Engine — single source of truth for analysis.

Extracts RMS timelines, classifies context (webcam vs desktop),
detects speech, finds silence regions, and generates zoom windows
with stepped scaling + micro-step easing.

Output contract:
  segments:     [{start, end, context}]          — kept segments after silence cuts
  zoom_windows: [{start, end, scale, center_x, center_y}] — constant-scale windows (webcam only)
  silence_cuts: [{start, end}]                   — removed regions
  stats:        {total_duration, output_duration, silence_removed, silence_pct,
                 segment_count, zoom_window_count, max_zoom_used}
"""

from __future__ import annotations

import logging
import math
import struct
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Config (exposed to UI)
# ---------------------------------------------------------------------------

@dataclass
class AnalysisConfig:
    silence_threshold_db: float = -40.0   # dB, UI range -70..-20
    min_silence_duration: float = 1.5     # seconds, UI range 1..10
    max_zoom: float = 2.5                 # UI range 1.5..3.0
    zoom_speed: str = "medium"            # "smooth" | "medium" | "snappy" | "instant"
    use_whisper: bool = False             # opt-in: whisper speech detection
    whisper_model_size: str = "base"      # "tiny" | "base" | "small" | "medium"

# ---------------------------------------------------------------------------
# Internal constants (not exposed)
# ---------------------------------------------------------------------------

_FPS = 30                        # RMS timeline resolution
_DESKTOP_THRESHOLD_DB = -45.0
_SPEECH_THRESHOLD_DB = -40.0
_CONTEXT_DEBOUNCE_FRAMES = 8     # ~0.27s
_SPEECH_ATTACK_FRAMES = 5        # ~0.17s
_SPEECH_RELEASE_FRAMES = 12      # ~0.40s
_SILENCE_EDGE_HOLD = 0.5         # keep 0.5s at edges of cut
_ZOOM_STEPS = 8                  # micro-step count for easing

_ZOOM_SPEED_DURATION = {
    "smooth": 0.50,
    "medium": 0.35,
    "snappy": 0.25,
    "instant": 0.001,
}

# Stepped zoom thresholds (continuous speech duration → target scale)
_ZOOM_STEP_THRESHOLDS = [
    (0.5, 1.5),   # after 0.5s of speech
    (2.0, 2.0),   # after 2s
    (4.0, None),   # after 4s → max_zoom (filled at runtime)
]

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _db_to_linear(db: float) -> float:
    """Convert dB to linear amplitude (0..1 range for normalized RMS)."""
    return 10.0 ** (db / 20.0)


def _extract_rms_timeline(video_path: str, track_index: int, fps: int = _FPS) -> List[float]:
    """
    Extract per-frame RMS values from an audio track.
    Returns list of linear RMS values at `fps` resolution.
    """
    samples_per_frame = 16000 // fps
    bytes_per_frame = samples_per_frame * 2  # s16le

    cmd = [
        "ffmpeg", "-y", "-i", video_path,
        "-map", f"0:a:{track_index}",
        "-ac", "1", "-ar", "16000",
        "-f", "s16le", "-"
    ]

    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except FileNotFoundError:
        log.error("ffmpeg not found")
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
        rms = math.sqrt(sum_sq / count) / 32768.0  # normalize to 0..1
        rms_values.append(rms)

    proc.wait()
    return rms_values


def _hysteresis_bool(
    values: List[float],
    threshold: float,
    attack_frames: int,
    release_frames: int,
) -> List[bool]:
    """
    Apply hysteresis to a signal: require `attack_frames` consecutive
    above-threshold to turn ON, and `release_frames` below to turn OFF.
    """
    n = len(values)
    result = [False] * n
    state = False
    counter = 0

    for i in range(n):
        above = values[i] >= threshold
        if state:
            if not above:
                counter += 1
                if counter >= release_frames:
                    state = False
                    counter = 0
            else:
                counter = 0
        else:
            if above:
                counter += 1
                if counter >= attack_frames:
                    state = True
                    counter = 0
            else:
                counter = 0
        result[i] = state

    return result


def _debounce_context(
    desktop_active: List[bool],
    debounce_frames: int,
) -> List[str]:
    """
    Classify each frame as 'desktop' or 'webcam' with debounce.
    Desktop wins if active; switching requires debounce_frames of
    consistent opposite state.
    """
    n = len(desktop_active)
    context = ["webcam"] * n
    state = "desktop" if desktop_active[0] else "webcam"
    counter = 0

    for i in range(n):
        target = "desktop" if desktop_active[i] else "webcam"
        if target != state:
            counter += 1
            if counter >= debounce_frames:
                state = target
                counter = 0
        else:
            counter = 0
        context[i] = state

    return context


# ---------------------------------------------------------------------------
# Core analysis
# ---------------------------------------------------------------------------

def analyze(
    video_path: str,
    mic_track: int,
    desktop_track: int,
    webcam_regions: Optional[List[Dict[str, Any]]] = None,
    config: Optional[AnalysisConfig] = None,
) -> Dict[str, Any]:
    """
    Run full analysis on a video file.

    Returns dict with: segments, zoom_windows, silence_cuts, stats
    """
    if config is None:
        config = AnalysisConfig()

    if webcam_regions is None:
        webcam_regions = []

    # --- 1. Extract RMS timelines ---
    log.info("Extracting mic RMS timeline (track %d)...", mic_track)
    mic_rms = _extract_rms_timeline(video_path, mic_track, _FPS)
    if not mic_rms:
        return _empty_result()

    desktop_rms: List[float] = []
    if desktop_track >= 0 and desktop_track != mic_track:
        log.info("Extracting desktop RMS timeline (track %d)...", desktop_track)
        desktop_rms = _extract_rms_timeline(video_path, desktop_track, _FPS)

    n_frames = len(mic_rms)
    total_duration = n_frames / _FPS

    # Diagnostic: log RMS stats
    mic_avg = sum(mic_rms) / len(mic_rms) if mic_rms else 0
    mic_max = max(mic_rms) if mic_rms else 0
    log.info("Mic RMS: %d frames, avg=%.6f, max=%.6f", len(mic_rms), mic_avg, mic_max)
    if desktop_rms:
        desk_avg = sum(desktop_rms) / len(desktop_rms)
        desk_max = max(desktop_rms)
        log.info("Desktop RMS: %d frames, avg=%.6f, max=%.6f", len(desktop_rms), desk_avg, desk_max)

    # --- 2. Context classification ---
    # Desktop audio LOUD = desktop moment (video playing)
    # Desktop audio QUIET = webcam moment (user paused video to react)
    desktop_thresh_lin = _db_to_linear(_DESKTOP_THRESHOLD_DB)
    if desktop_rms:
        desktop_loud = [v >= desktop_thresh_lin for v in desktop_rms[:n_frames]]
        while len(desktop_loud) < n_frames:
            desktop_loud.append(False)
    else:
        # No separate desktop track → everything is webcam context
        desktop_loud = [False] * n_frames

    context_per_frame = _debounce_context(desktop_loud, _CONTEXT_DEBOUNCE_FRAMES)

    # Diagnostic: log context stats
    webcam_frames = sum(1 for c in context_per_frame if c == "webcam")
    desktop_frames = n_frames - webcam_frames
    log.info("Context: %d webcam frames (%.1f%%), %d desktop frames (%.1f%%)",
             webcam_frames, webcam_frames / n_frames * 100,
             desktop_frames, desktop_frames / n_frames * 100)

    # --- 3. Speech detection (whisper or RMS hysteresis) ---
    transcript = None
    speech_active: List[bool] = []

    if config.use_whisper:
        try:
            from core.video.whisper_offline import transcribe_offline
            log.info("Running whisper speech detection (model=%s)...", config.whisper_model_size)
            transcript = transcribe_offline(
                video_path, mic_track, model_size=config.whisper_model_size,
            )
            speech_active = transcript.speech_timeline(_FPS, n_frames)
            log.info("Whisper: %d words, %.1fs duration",
                     len(transcript.words), transcript.duration)
        except Exception as e:
            log.warning("Whisper failed, falling back to RMS: %s", e)
            speech_active = []

    if not speech_active:
        speech_thresh_lin = _db_to_linear(_SPEECH_THRESHOLD_DB)
        speech_active = _hysteresis_bool(
            mic_rms, speech_thresh_lin,
            _SPEECH_ATTACK_FRAMES, _SPEECH_RELEASE_FRAMES,
        )

    speech_frames = sum(1 for s in speech_active if s)
    log.info("Speech: %d active frames (%.1f%%) out of %d%s",
             speech_frames, speech_frames / n_frames * 100 if n_frames else 0,
             n_frames, " (whisper)" if transcript else " (RMS hysteresis)")

    # --- 4. Silence detection ---
    silence_thresh_lin = _db_to_linear(config.silence_threshold_db)
    min_silence_frames = int(config.min_silence_duration * _FPS)
    hold_frames = int(_SILENCE_EDGE_HOLD * _FPS)

    # Editing philosophy:
    #   Desktop active (video playing) → NO edits at all. Keep everything.
    #   Webcam moments (video paused, creator talking) → cut silence, apply zooms.
    #
    # So we only look for silence within webcam-context frames.
    # A frame is "cuttable silence" if: context==webcam AND mic is quiet.
    cuttable = []
    for i in range(n_frames):
        is_webcam = context_per_frame[i] == "webcam"
        mic_quiet = mic_rms[i] < silence_thresh_lin
        cuttable.append(is_webcam and mic_quiet)

    # Find contiguous cuttable regions
    raw_silence_regions: List[Tuple[int, int]] = []
    in_silence = False
    sil_start = 0
    for i in range(n_frames):
        if cuttable[i]:
            if not in_silence:
                sil_start = i
                in_silence = True
        else:
            if in_silence:
                raw_silence_regions.append((sil_start, i))
                in_silence = False
    if in_silence:
        raw_silence_regions.append((sil_start, n_frames))

    # Diagnostics
    webcam_frames = sum(1 for c in context_per_frame if c == "webcam")
    cuttable_count = sum(1 for c in cuttable if c)
    log.info("Webcam frames: %d (%.1f%%), Cuttable silence in webcam: %d frames (%.1f%%)",
             webcam_frames, webcam_frames / n_frames * 100,
             cuttable_count, cuttable_count / n_frames * 100)

    # Filter: must meet min duration
    silence_cuts: List[Dict[str, float]] = []
    for s_start, s_end in raw_silence_regions:
        dur_frames = s_end - s_start
        if dur_frames < min_silence_frames:
            continue

        # Apply edge hold: shrink the cut region to keep natural breaths
        cut_start = s_start + hold_frames
        cut_end = s_end - hold_frames
        if cut_start >= cut_end:
            continue

        silence_cuts.append({
            "start": round(cut_start / _FPS, 3),
            "end": round(cut_end / _FPS, 3),
        })

    log.info("Silence: %d raw regions, %d cuts after filtering (threshold=%.1f dB, min_dur=%.1fs)",
             len(raw_silence_regions), len(silence_cuts),
             config.silence_threshold_db, config.min_silence_duration)

    # --- 5. Build kept segments from silence cuts ---
    segments = _build_segments(total_duration, silence_cuts, context_per_frame, _FPS)

    # --- 6. Generate zoom windows from speech in webcam context ---
    # Zooms are independent of silence cuts. They're driven directly by
    # speech detection within webcam-context frames.
    zoom_windows = _build_zoom_windows(
        speech_active, context_per_frame,
        webcam_regions, config, _FPS, total_duration,
    )

    # --- 7. Stats ---
    silence_removed = sum(c["end"] - c["start"] for c in silence_cuts)
    output_duration = sum(s["end"] - s["start"] for s in segments)
    max_zoom_used = max((zw["scale"] for zw in zoom_windows), default=1.0)

    stats = {
        "total_duration": round(total_duration, 2),
        "output_duration": round(output_duration, 2),
        "silence_removed": round(silence_removed, 2),
        "silence_pct": round(silence_removed / total_duration * 100, 1) if total_duration > 0 else 0,
        "segment_count": len(segments),
        "zoom_window_count": len(zoom_windows),
        "max_zoom_used": round(max_zoom_used, 2),
    }

    return {
        "success": True,
        "segments": segments,
        "zoom_windows": zoom_windows,
        "silence_cuts": silence_cuts,
        "stats": stats,
        "transcript": transcript.to_dict() if transcript else None,
    }


# ---------------------------------------------------------------------------
# Segment builder
# ---------------------------------------------------------------------------

def _build_segments(
    total_duration: float,
    silence_cuts: List[Dict[str, float]],
    context_per_frame: List[str],
    fps: int,
) -> List[Dict[str, Any]]:
    """
    Build kept segments by subtracting silence_cuts from [0, total_duration].
    Each segment gets a context label based on majority vote of its frames.
    """
    # Sort cuts
    cuts_sorted = sorted(silence_cuts, key=lambda c: c["start"])

    kept_ranges: List[Tuple[float, float]] = []
    cursor = 0.0
    for cut in cuts_sorted:
        if cut["start"] > cursor:
            kept_ranges.append((cursor, cut["start"]))
        cursor = max(cursor, cut["end"])
    if cursor < total_duration:
        kept_ranges.append((cursor, total_duration))

    # Assign context to each segment
    segments: List[Dict[str, Any]] = []
    for start, end in kept_ranges:
        if end - start < 0.05:
            continue
        # Majority context
        s_frame = int(start * fps)
        e_frame = int(end * fps)
        e_frame = min(e_frame, len(context_per_frame))
        if s_frame >= e_frame:
            ctx = "webcam"
        else:
            webcam_count = sum(1 for i in range(s_frame, e_frame) if context_per_frame[i] == "webcam")
            ctx = "webcam" if webcam_count > (e_frame - s_frame) / 2 else "desktop"

        segments.append({
            "start": round(start, 3),
            "end": round(end, 3),
            "context": ctx,
        })

    return segments


# ---------------------------------------------------------------------------
# Zoom window builder
# ---------------------------------------------------------------------------

def _get_webcam_center(
    timestamp: float,
    webcam_regions: List[Dict[str, Any]],
    video_width: int = 1920,
    video_height: int = 1080,
) -> Tuple[float, float]:
    """Get normalized center (0..1) of the active webcam region at a given time."""
    for r in webcam_regions:
        if r.get("start_time", 0) <= timestamp <= r.get("end_time", 1e9):
            rx = r.get("x", 0)
            ry = r.get("y", 0)
            rw = r.get("w", video_width)
            rh = r.get("h", video_height)
            cx = (rx + rw / 2) / video_width
            cy = (ry + rh / 2) / video_height
            return (round(cx, 4), round(cy, 4))
    return (0.5, 0.5)


def _target_scale_for_duration(speech_dur: float, max_zoom: float) -> float:
    """Determine target stepped scale based on continuous speech duration."""
    thresholds = [
        (4.0, max_zoom),
        (2.0, 2.0),
        (0.5, 1.5),
    ]
    for dur_thresh, scale in thresholds:
        if speech_dur >= dur_thresh:
            return min(scale, max_zoom)
    return 1.0


def _build_zoom_windows(
    speech_active: List[bool],
    context_per_frame: List[str],
    webcam_regions: List[Dict[str, Any]],
    config: AnalysisConfig,
    fps: int,
    total_duration: float,
) -> List[Dict[str, Any]]:
    """
    Generate zoom windows driven by speech within webcam-context frames.

    Walks every frame. During webcam context, tracks continuous speech duration
    and maps it to a progressive zoom scale. During desktop context, zoom is
    always 1.0 (no edits). Transitions between scales use micro-step easing.
    """
    n_frames = len(speech_active)
    transition_dur = _ZOOM_SPEED_DURATION.get(config.zoom_speed, 0.35)
    zoom_windows: List[Dict[str, Any]] = []

    current_scale = 1.0
    window_start = 0.0
    continuous_speech = 0.0
    silence_duration = 0.0

    for f in range(n_frames):
        t = f / fps
        ctx = context_per_frame[f] if f < len(context_per_frame) else "desktop"
        is_speaking = speech_active[f]

        if ctx == "desktop":
            # Desktop context → always scale 1.0, reset speech tracking
            target = 1.0
            continuous_speech = 0.0
            silence_duration = 0.0
        else:
            # Webcam context → track speech and compute progressive zoom
            if is_speaking:
                continuous_speech += 1.0 / fps
                silence_duration = 0.0
            else:
                silence_duration += 1.0 / fps
                if silence_duration > 2.0:
                    continuous_speech = 0.0
                elif silence_duration > 0.8:
                    continuous_speech = max(0, continuous_speech - 1.0 / fps)

            target = _target_scale_for_duration(continuous_speech, config.max_zoom)

        if abs(target - current_scale) > 0.01:
            # Emit current window
            window_end = t
            if window_end > window_start + 0.01:
                cx, cy = _get_webcam_center((window_start + window_end) / 2, webcam_regions)
                zoom_windows.append({
                    "start": round(window_start, 3),
                    "end": round(window_end, 3),
                    "scale": round(current_scale, 3),
                    "center_x": cx,
                    "center_y": cy,
                })

            # Generate transition (skip micro-steps for instant/sub-frame)
            if transition_dur >= 1.0 / fps:
                micro_windows = _micro_step_transition(
                    t, current_scale, target, transition_dur,
                    total_duration, webcam_regions,
                )
                zoom_windows.extend(micro_windows)
                current_scale = target
                window_start = t + transition_dur
            else:
                # Instant: jump directly to target scale, no transition
                current_scale = target
                window_start = t

    # Emit final window
    if window_start < total_duration:
        cx, cy = _get_webcam_center((window_start + total_duration) / 2, webcam_regions)
        zoom_windows.append({
            "start": round(window_start, 3),
            "end": round(total_duration, 3),
            "scale": round(current_scale, 3),
            "center_x": cx,
            "center_y": cy,
        })

    # Merge adjacent windows with same scale
    zoom_windows = _merge_zoom_windows(zoom_windows)

    # Filter out 1.0x windows (no zoom = no edit needed)
    zoom_windows = [w for w in zoom_windows if w["scale"] > 1.001]

    log.info("Zoom: %d windows generated (max_zoom=%.1fx, speed=%s)",
             len(zoom_windows), config.max_zoom, config.zoom_speed)

    return zoom_windows


def _micro_step_transition(
    start_time: float,
    from_scale: float,
    to_scale: float,
    duration: float,
    max_time: float,
    webcam_regions: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """
    Generate micro-step constant-scale windows to simulate eased transition.
    Uses ease-in-out curve split into _ZOOM_STEPS sub-windows.
    """
    windows: List[Dict[str, Any]] = []
    # Ensure each step is at least one frame long to avoid sub-frame chunks
    # that break FFmpeg rendering during export
    frame_dur = 1.0 / 30  # minimum step = 1 frame at 30fps
    num_steps = max(1, min(_ZOOM_STEPS, int(duration / frame_dur)))
    step_dur = duration / num_steps

    for i in range(num_steps):
        t0 = start_time + i * step_dur
        t1 = start_time + (i + 1) * step_dur
        if t0 >= max_time:
            break
        t1 = min(t1, max_time)

        # Ease-in-out interpolation
        progress = (i + 0.5) / num_steps
        ease = 0.5 - 0.5 * math.cos(math.pi * progress)
        scale = from_scale + (to_scale - from_scale) * ease

        cx, cy = _get_webcam_center((t0 + t1) / 2, webcam_regions)
        windows.append({
            "start": round(t0, 3),
            "end": round(t1, 3),
            "scale": round(scale, 3),
            "center_x": cx,
            "center_y": cy,
        })

    return windows


def _merge_zoom_windows(windows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Merge adjacent zoom windows with the same scale and center."""
    if not windows:
        return []

    merged: List[Dict[str, Any]] = [windows[0].copy()]
    for w in windows[1:]:
        prev = merged[-1]
        same_scale = abs(prev["scale"] - w["scale"]) < 0.001
        same_center = (abs(prev["center_x"] - w["center_x"]) < 0.001 and
                       abs(prev["center_y"] - w["center_y"]) < 0.001)
        contiguous = abs(prev["end"] - w["start"]) < 0.05

        if same_scale and same_center and contiguous:
            prev["end"] = w["end"]
        else:
            merged.append(w.copy())

    return merged


def _empty_result() -> Dict[str, Any]:
    return {
        "success": False,
        "error": "No audio data extracted",
        "segments": [],
        "zoom_windows": [],
        "silence_cuts": [],
        "stats": {
            "total_duration": 0, "output_duration": 0,
            "silence_removed": 0, "silence_pct": 0,
            "segment_count": 0, "zoom_window_count": 0,
            "max_zoom_used": 0,
        },
    }
