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
    zoom_speed: str = "medium"            # "smooth" | "medium" | "snappy"
    use_whisper: bool = False             # use whisper for speech detection
    whisper_model_size: str = "base"      # "tiny" | "base" | "small"

# ---------------------------------------------------------------------------
# Internal constants (not exposed)
# ---------------------------------------------------------------------------

_FPS = 30                        # RMS timeline resolution
_DESKTOP_THRESHOLD_DB = -45.0
_SPEECH_THRESHOLD_DB_FALLBACK = -40.0  # fallback if calibration fails
_SPEECH_ABOVE_NOISE_DB = 12.0    # speech threshold = noise_floor + this many dB
_NOISE_FLOOR_PERCENTILE = 0.10   # use 10th percentile of mic RMS as noise floor
_CONTEXT_DEBOUNCE_FRAMES = 8     # ~0.27s
_SPEECH_ATTACK_FRAMES = 5        # ~0.17s
_SPEECH_RELEASE_FRAMES = 12      # ~0.40s
_SILENCE_EDGE_HOLD = 0.5         # keep 0.5s at edges of cut
_ZOOM_STEPS = 8                  # micro-step count for easing

def _calibrate_noise_floor(mic_rms: List[float]) -> float:
    """
    Auto-detect mic noise floor from the quietest percentile of frames.
    Returns the calibrated speech threshold as a linear amplitude.

    Method: sort RMS values, take the 10th percentile as the noise floor,
    then set speech threshold = noise_floor * 10^(12dB/20) ≈ noise_floor * 4x.
    This adapts to any mic, room, or gain setting.
    """
    if not mic_rms:
        return _db_to_linear(_SPEECH_THRESHOLD_DB_FALLBACK)

    # Filter out true zeros (digital silence / muted frames)
    nonzero = [v for v in mic_rms if v > 1e-7]
    if len(nonzero) < 100:
        # Not enough data to calibrate — use fallback
        return _db_to_linear(_SPEECH_THRESHOLD_DB_FALLBACK)

    sorted_rms = sorted(nonzero)
    idx = int(len(sorted_rms) * _NOISE_FLOOR_PERCENTILE)
    noise_floor = sorted_rms[idx]

    # Speech threshold = noise_floor + _SPEECH_ABOVE_NOISE_DB
    multiplier = 10.0 ** (_SPEECH_ABOVE_NOISE_DB / 20.0)  # ~4x for 12dB
    threshold = noise_floor * multiplier

    # Clamp to sane range: at least -55dB, at most -25dB
    min_thresh = _db_to_linear(-55.0)
    max_thresh = _db_to_linear(-25.0)
    threshold = max(min_thresh, min(threshold, max_thresh))

    # Log the calibration result
    noise_db = 20.0 * math.log10(noise_floor) if noise_floor > 0 else -100
    thresh_db = 20.0 * math.log10(threshold) if threshold > 0 else -100
    log.info("Noise floor calibration: floor=%.6f (%.1f dB), speech_threshold=%.6f (%.1f dB)",
             noise_floor, noise_db, threshold, thresh_db)

    return threshold


_ZOOM_SPEED_DURATION = {
    "smooth": 0.50,
    "medium": 0.35,
    "snappy": 0.25,
    "instant": 0.03,
}

# Two-phase zoom: per segment, only 2 zoom levels are ever applied.
# Phase 1 (engage): after _ZOOM_ENGAGE_S of speech → intermediate scale
# Phase 2 (peak):   after _ZOOM_PEAK_S of speech → always max_zoom
# The intermediate scale is chosen from _ZOOM_INTERMEDIATE_OPTIONS based
# on the average RMS energy at the moment speech starts.
_ZOOM_ENGAGE_S = 0.5     # seconds of speech to trigger intermediate
_ZOOM_PEAK_S = 3.0       # seconds of speech to trigger max_zoom
_ZOOM_INTERMEDIATE_OPTIONS = [1.2, 1.5, 1.8, 2.0]  # picked by RMS quartile
_JCUT_DELAY_S = 0.2      # audio leads video by 0.2s at context transitions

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

    # --- 3. Speech detection ---
    transcript_data = None

    if config.use_whisper:
        # Whisper-based speech detection: ground-truth word timestamps
        try:
            from core.video.whisper_offline import transcribe_offline
            log.info("Running whisper speech detection (model=%s)...",
                     config.whisper_model_size)
            transcript = transcribe_offline(
                video_path, mic_track, config.whisper_model_size,
            )
            if transcript and transcript.words:
                speech_active = transcript.speech_timeline(_FPS, n_frames)
                transcript_data = transcript.to_dict()
                speech_frames = sum(1 for s in speech_active if s)
                log.info("Speech (whisper): %d active frames (%.1f%%), %d words",
                         speech_frames,
                         speech_frames / n_frames * 100 if n_frames else 0,
                         len(transcript.words))
            else:
                log.warning("Whisper returned no words, falling back to RMS")
                config = AnalysisConfig(
                    silence_threshold_db=config.silence_threshold_db,
                    min_silence_duration=config.min_silence_duration,
                    max_zoom=config.max_zoom,
                    zoom_speed=config.zoom_speed,
                    use_whisper=False,
                )
        except Exception as e:
            log.warning("Whisper failed (%s), falling back to RMS", e)
            config = AnalysisConfig(
                silence_threshold_db=config.silence_threshold_db,
                min_silence_duration=config.min_silence_duration,
                max_zoom=config.max_zoom,
                zoom_speed=config.zoom_speed,
                use_whisper=False,
            )

    if not config.use_whisper:
        # RMS-based speech detection (fallback or default)
        speech_thresh_lin = _calibrate_noise_floor(mic_rms)
        speech_active = _hysteresis_bool(
            mic_rms, speech_thresh_lin,
            _SPEECH_ATTACK_FRAMES, _SPEECH_RELEASE_FRAMES,
        )
        speech_thresh_db = 20.0 * math.log10(speech_thresh_lin) if speech_thresh_lin > 0 else -100
        speech_frames = sum(1 for s in speech_active if s)
        log.info("Speech (RMS): %d active frames (%.1f%%) out of %d (threshold=%.1f dB)",
                 speech_frames, speech_frames / n_frames * 100 if n_frames else 0,
                 n_frames, speech_thresh_db)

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

    # Filter: must meet min duration (edge silences always cut)
    silence_cuts: List[Dict[str, float]] = []
    for s_start, s_end in raw_silence_regions:
        dur_frames = s_end - s_start

        # Priority silence cutting: edge silences are ALWAYS cut regardless
        # of min_silence_duration, so the export starts/ends at exact speech.
        # Middle silences must meet the min duration threshold.
        touches_start = s_start <= 1          # within 1 frame of video start
        touches_end = s_end >= n_frames - 1   # within 1 frame of video end
        is_edge = touches_start or touches_end

        if not is_edge and dur_frames < min_silence_frames:
            continue

        hold_left = 0 if touches_start else hold_frames
        hold_right = 0 if touches_end else hold_frames

        cut_start = s_start + hold_left
        cut_end = s_end - hold_right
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
        mic_rms=mic_rms,
    )

    # --- 7. Downsample RMS + context for frontend waveform ---
    waveform_points = min(n_frames, 1000)
    step = max(1, n_frames // waveform_points)

    mic_rms_ds: List[float] = []
    desktop_rms_ds: List[float] = []
    context_ds: List[str] = []
    for i in range(0, n_frames, step):
        chunk_end = min(i + step, n_frames)
        # Peak RMS in chunk (better visual than average)
        mic_rms_ds.append(round(max(mic_rms[i:chunk_end]), 5))
        if desktop_rms:
            desktop_rms_ds.append(round(max(desktop_rms[i:chunk_end]) if chunk_end <= len(desktop_rms) else 0, 5))
        else:
            desktop_rms_ds.append(0.0)
        # Majority context in chunk
        webcam_c = sum(1 for j in range(i, chunk_end) if context_per_frame[j] == "webcam")
        context_ds.append("webcam" if webcam_c > (chunk_end - i) / 2 else "desktop")

    # --- 8. Stats ---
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

    result = {
        "success": True,
        "segments": segments,
        "zoom_windows": zoom_windows,
        "silence_cuts": silence_cuts,
        "stats": stats,
        "waveform": {
            "mic_rms": mic_rms_ds,
            "desktop_rms": desktop_rms_ds,
            "context": context_ds,
            "sample_count": len(mic_rms_ds),
            "duration": round(total_duration, 3),
        },
    }
    if transcript_data:
        result["transcript"] = transcript_data
    return result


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


def _pick_intermediate_scale(rms_value: float, rms_baseline: float) -> float:
    """
    Pick one intermediate zoom scale from 4 options based on RMS energy.
    Quieter speech → lower option (1.2x), louder → higher (2.0x).
    """
    if rms_baseline <= 0 or rms_value <= 0:
        return _ZOOM_INTERMEDIATE_OPTIONS[1]  # default to 1.5x
    ratio = rms_value / rms_baseline
    # Map ratio to quartile index: <0.7 → 0, 0.7-1.0 → 1, 1.0-1.5 → 2, >1.5 → 3
    if ratio < 0.7:
        idx = 0
    elif ratio < 1.0:
        idx = 1
    elif ratio < 1.5:
        idx = 2
    else:
        idx = 3
    return _ZOOM_INTERMEDIATE_OPTIONS[idx]


def _target_scale_2phase(
    speech_dur: float, max_zoom: float, intermediate: float,
) -> float:
    """
    Two-phase zoom: returns 1.0, intermediate, or max_zoom.
    Only 2 zoom levels are ever applied per speech segment.
    """
    if speech_dur >= _ZOOM_PEAK_S:
        return min(max_zoom, max_zoom)
    if speech_dur >= _ZOOM_ENGAGE_S:
        return min(intermediate, max_zoom)
    return 1.0


def _build_zoom_windows(
    speech_active: List[bool],
    context_per_frame: List[str],
    webcam_regions: List[Dict[str, Any]],
    config: AnalysisConfig,
    fps: int,
    total_duration: float,
    mic_rms: Optional[List[float]] = None,
) -> List[Dict[str, Any]]:
    """
    Generate zoom windows driven by speech within webcam-context frames.

    Walks every frame. During webcam context, tracks continuous speech duration
    (weighted by mic energy) and maps it to a progressive zoom scale. During
    desktop context, zoom is always 1.0 (no edits). Transitions between scales
    use micro-step easing.

    RMS weighting: louder speech accumulates continuous_speech faster,
    creating more aggressive zoom for energetic moments and gentler zoom
    for calm speech. The weight range is 0.5x–2.0x of base rate.
    """
    n_frames = len(speech_active)
    transition_dur = _ZOOM_SPEED_DURATION.get(config.zoom_speed, 0.35)
    zoom_windows: List[Dict[str, Any]] = []

    # Compute RMS baseline for weighting (average of speaking frames only)
    rms_baseline = 0.0
    if mic_rms:
        speaking_rms = [mic_rms[i] for i in range(min(n_frames, len(mic_rms))) if speech_active[i]]
        rms_baseline = sum(speaking_rms) / len(speaking_rms) if speaking_rms else 0.0
    log.info("Zoom RMS baseline: %.6f (from %d speaking frames)",
             rms_baseline, len(speaking_rms) if mic_rms else 0)

    current_scale = 1.0
    window_start = 0.0
    continuous_speech = 0.0
    silence_duration = 0.0
    # Per-speech-run intermediate scale (picked once at onset, held for the run)
    seg_intermediate = _ZOOM_INTERMEDIATE_OPTIONS[1]  # default
    prev_ctx = "desktop"
    jcut_suppress_until = -1.0  # J-cut: suppress zoom until this timestamp

    for f in range(n_frames):
        t = f / fps
        ctx = context_per_frame[f] if f < len(context_per_frame) else "desktop"
        is_speaking = speech_active[f]

        # J-cut: when transitioning desktop→webcam, delay zoom by _JCUT_DELAY_S
        # so the viewer hears the creator before the visual zoom kicks in.
        if ctx == "webcam" and prev_ctx == "desktop":
            jcut_suppress_until = t + _JCUT_DELAY_S
        prev_ctx = ctx

        if ctx == "desktop":
            # Desktop context → always scale 1.0, reset speech tracking
            target = 1.0
            continuous_speech = 0.0
            silence_duration = 0.0
        else:
            # Webcam context → track speech and compute progressive zoom
            if is_speaking:
                # RMS-weighted accumulation: louder = faster zoom ramp
                rms_weight = 1.0
                if mic_rms and rms_baseline > 0 and f < len(mic_rms):
                    ratio = mic_rms[f] / rms_baseline
                    # Clamp weight to 0.5x–2.0x range
                    rms_weight = max(0.5, min(2.0, ratio))

                was_silent = continuous_speech < 0.01
                continuous_speech += (1.0 / fps) * rms_weight
                silence_duration = 0.0

                # Pick intermediate scale ONCE at the start of each speech run
                if was_silent and mic_rms and f < len(mic_rms):
                    seg_intermediate = _pick_intermediate_scale(
                        mic_rms[f], rms_baseline,
                    )
            else:
                silence_duration += 1.0 / fps
                if silence_duration > 2.0:
                    continuous_speech = 0.0
                elif silence_duration > 0.8:
                    continuous_speech = max(0, continuous_speech - 1.0 / fps)

            target = _target_scale_2phase(
                continuous_speech, config.max_zoom, seg_intermediate,
            )

            # J-cut suppression: hold zoom at 1.0 during the delay window
            if t < jcut_suppress_until:
                target = 1.0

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

            if config.zoom_speed == "instant":
                # Instant zoom: jump directly to target scale, no transition
                current_scale = target
                window_start = t
            else:
                # Animated transition: micro-step easing over transition_dur
                micro_windows = _micro_step_transition(
                    t, current_scale, target, transition_dur,
                    total_duration, webcam_regions,
                )
                zoom_windows.extend(micro_windows)
                current_scale = target
                window_start = t + transition_dur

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

    # --- Energy burst detection (laughter/gasps/exclamations) ---
    # Short loud bursts (>2x average RMS, <0.5s) that aren't sustained speech
    # get a quick zoom punch for emphasis.
    if mic_rms and rms_baseline > 0:
        burst_windows = _detect_energy_bursts(
            mic_rms, speech_active, context_per_frame,
            rms_baseline, config.max_zoom, fps, webcam_regions,
        )
        if burst_windows:
            zoom_windows.extend(burst_windows)
            log.info("Burst detection: %d zoom punches added", len(burst_windows))

    # Merge adjacent windows with same scale
    zoom_windows = _merge_zoom_windows(zoom_windows)

    # Filter out 1.0x windows (no zoom = no edit needed)
    zoom_windows = [w for w in zoom_windows if w["scale"] > 1.001]

    log.info("Zoom: %d windows generated (max_zoom=%.1fx, speed=%s)",
             len(zoom_windows), config.max_zoom, config.zoom_speed)

    return zoom_windows


def _detect_energy_bursts(
    mic_rms: List[float],
    speech_active: List[bool],
    context_per_frame: List[str],
    rms_baseline: float,
    max_zoom: float,
    fps: int,
    webcam_regions: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """
    Detect short loud bursts (laughter, gasps, exclamations) that aren't
    sustained speech. These are high-energy reaction moments that the speech
    tracker misses because they're too brief to accumulate continuous_speech.

    Criteria:
    - Webcam context only
    - RMS > 2x baseline for at least 3 frames (~0.1s)
    - Burst duration < 0.5s (15 frames)
    - NOT already in sustained speech (speech_active was False just before)

    Each detected burst gets a quick zoom punch to max_zoom for ~0.3s.
    """
    n = min(len(mic_rms), len(speech_active), len(context_per_frame))
    burst_threshold = rms_baseline * 2.0
    min_burst_frames = 3       # ~0.1s minimum burst
    max_burst_frames = int(0.5 * fps)  # 0.5s max
    punch_duration = 0.3       # how long the zoom punch lasts
    cooldown_frames = int(1.5 * fps)  # minimum gap between bursts

    bursts: List[Dict[str, Any]] = []
    last_burst_end = -cooldown_frames

    i = 0
    while i < n:
        # Skip non-webcam or quiet frames
        if context_per_frame[i] != "webcam" or mic_rms[i] < burst_threshold:
            i += 1
            continue

        # Check if this is NOT sustained speech (was silent in recent frames)
        lookback = max(0, i - 5)
        was_speaking = any(speech_active[j] for j in range(lookback, i))

        # Find burst extent
        burst_start = i
        while i < n and mic_rms[i] >= burst_threshold and context_per_frame[i] == "webcam":
            i += 1
        burst_end = i
        burst_len = burst_end - burst_start

        # Validate: right duration, not sustained speech, past cooldown
        if (min_burst_frames <= burst_len <= max_burst_frames
                and not was_speaking
                and burst_start - last_burst_end >= cooldown_frames):
            t = burst_start / fps
            cx, cy = _get_webcam_center(t, webcam_regions)
            bursts.append({
                "start": round(t, 3),
                "end": round(t + punch_duration, 3),
                "scale": round(max_zoom, 3),
                "center_x": cx,
                "center_y": cy,
            })
            last_burst_end = burst_end

    return bursts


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
    step_dur = duration / _ZOOM_STEPS

    for i in range(_ZOOM_STEPS):
        t0 = start_time + i * step_dur
        t1 = start_time + (i + 1) * step_dur
        if t0 >= max_time:
            break
        t1 = min(t1, max_time)

        # Ease-in-out interpolation
        progress = (i + 0.5) / _ZOOM_STEPS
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
