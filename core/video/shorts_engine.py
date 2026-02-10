"""
Shorts generation engine for reaction content.

Detects the best reaction moments in a video for YouTube Shorts / TikTok.
Designed specifically for reaction streamers — finds moments with:
  SETUP (what's happening in the video) → MOMENT (something unexpected) → REACTION (creator's response)

Pipeline:
1. Extract RMS energy timelines (mic + desktop)
2. Classify context (webcam vs desktop active)
3. Transcribe both tracks with faster-whisper (word-level timestamps)
4. Detect reaction events (energy spikes + context transitions + transcript)
5. Score and rank candidates
6. Return top N candidates with clip boundaries
"""

import json
import subprocess
import tempfile
import struct
import math
import logging
import os
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional, Tuple

log = logging.getLogger(__name__)

# Constants — match editor_engine
_FPS = 30
_DESKTOP_THRESHOLD_DB = -35
_CONTEXT_DEBOUNCE_FRAMES = int(0.5 * _FPS)


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass
class Word:
    """A single transcribed word with timestamps."""
    text: str
    start: float
    end: float
    confidence: float = 0.0


@dataclass
class TrackTranscript:
    """Full transcript for one audio track."""
    words: List[Word] = field(default_factory=list)
    full_text: str = ""
    language: str = "en"
    duration: float = 0.0


@dataclass
class ReactionEvent:
    """A detected reaction moment in the video."""
    timestamp: float           # Peak reaction time (seconds)
    setup_start: float         # Where the setup/context begins
    reaction_start: float      # Where the mic spike begins
    reaction_end: float        # Where the mic spike ends
    energy_delta: float        # Peak energy vs baseline ratio
    speech_rate: float         # Words per second during reaction
    setup_text: str = ""       # Desktop transcript during setup
    reaction_text: str = ""    # Creator's words during reaction
    score: float = 0.0


@dataclass
class ShortCandidate:
    """A ranked short candidate ready for user review."""
    rank: int
    clip_start: float
    clip_end: float
    duration: float
    score: float
    category: str              # "shocked", "funny", "hype", etc.
    setup_text: str
    reaction_text: str
    thumbnail_time: float      # Best frame for thumbnail

    def to_dict(self) -> Dict[str, Any]:
        return {
            "rank": self.rank,
            "clip_start": round(self.clip_start, 3),
            "clip_end": round(self.clip_end, 3),
            "duration": round(self.duration, 1),
            "score": round(self.score, 2),
            "category": self.category,
            "setup_text": self.setup_text,
            "reaction_text": self.reaction_text,
            "thumbnail_time": round(self.thumbnail_time, 3),
        }


# ---------------------------------------------------------------------------
# Audio helpers
# ---------------------------------------------------------------------------

def _db_to_linear(db: float) -> float:
    return 10 ** (db / 20.0)


def _extract_rms_timeline(video_path: str, track_index: int, fps: int = _FPS) -> List[float]:
    """Extract per-frame RMS values from an audio track."""
    samples_per_frame = 16000 // fps
    bytes_per_frame = samples_per_frame * 2

    cmd = [
        "ffmpeg", "-y", "-i", video_path,
        "-map", f"0:a:{track_index}",
        "-ac", "1", "-ar", "16000",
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
        log.error("ffmpeg failed for track %d (exit code %d). Check track exists.",
                  track_index, proc.returncode)
        return []

    if not rms_values:
        log.error("No RMS data extracted from track %d", track_index)
        return []

    log.info("Extracted %d RMS frames from track %d", len(rms_values), track_index)
    return rms_values


def _extract_audio_to_file(video_path: str, track_index: int, output_path: str) -> bool:
    """Extract audio track to 16kHz mono WAV for whisper."""
    cmd = [
        "ffmpeg", "-y", "-i", video_path,
        "-map", f"0:a:{track_index}",
        "-ac", "1", "-ar", "16000",
        "-f", "wav", output_path
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, timeout=600)
        if result.returncode != 0:
            log.error("ffmpeg audio extract failed: %s", result.stderr.decode()[:500])
        return result.returncode == 0
    except Exception as e:
        log.error("Audio extraction failed: %s", e)
        return False


# ---------------------------------------------------------------------------
# Context classification (same logic as editor_engine)
# ---------------------------------------------------------------------------

def _classify_context(desktop_rms: List[float], n_frames: int) -> List[str]:
    """Classify each frame as 'desktop' or 'webcam'."""
    desktop_thresh = _db_to_linear(_DESKTOP_THRESHOLD_DB)

    if desktop_rms:
        desktop_loud = [v >= desktop_thresh for v in desktop_rms[:n_frames]]
        while len(desktop_loud) < n_frames:
            desktop_loud.append(False)
    else:
        return ["webcam"] * n_frames

    # Debounce
    context = ["webcam"] * n_frames
    state = "desktop" if desktop_loud[0] else "webcam"
    counter = 0
    for i in range(n_frames):
        target = "desktop" if desktop_loud[i] else "webcam"
        if target != state:
            counter += 1
            if counter >= _CONTEXT_DEBOUNCE_FRAMES:
                state = target
                counter = 0
        else:
            counter = 0
        context[i] = state

    return context


# ---------------------------------------------------------------------------
# Transcription
# ---------------------------------------------------------------------------

def _build_full_transcript_text(transcript: TrackTranscript) -> str:
    """Build a readable transcript with timestamps for LLM analysis."""
    lines = []
    for word in transcript.words:
        lines.append(f"[{word.start:.1f}s] {word.text}")
    return "\n".join(lines)

def _load_whisper_model(model_size: str = "base"):
    """Load faster-whisper model with GPU fallback.
    Verifies inference works with a test transcription to catch missing CUDA libs (e.g. cuBLAS).
    """
    from faster_whisper import WhisperModel
    import numpy as np

    for device, compute in [("cuda", "float16"), ("cpu", "int8")]:
        try:
            log.info("Loading whisper: model=%s device=%s compute=%s", model_size, device, compute)
            model = WhisperModel(model_size, device=device, compute_type=compute)

            # Verify inference actually works (catches missing cuBLAS, etc.)
            test_audio = np.zeros(16000, dtype=np.float32)  # 1s silence
            list(model.transcribe(test_audio)[0])  # force evaluation

            log.info("Whisper model verified on %s", device)
            return model
        except Exception as e:
            log.warning("Whisper failed on %s: %s", device, e)
            if device == "cuda":
                log.info("Falling back to CPU...")
                continue
            raise

    raise RuntimeError("Could not load whisper model on any device")


def transcribe_track(
    video_path: str,
    track_index: int,
    model=None,
    model_size: str = "base",
) -> TrackTranscript:
    """
    Transcribe an audio track with word-level timestamps.
    Pass an existing model to avoid reloading for multiple tracks.
    """
    log.info("Transcribing track %d...", track_index)

    # Extract audio to temp file
    tmp_path = tempfile.mktemp(suffix=".wav")
    try:
        if not _extract_audio_to_file(video_path, track_index, tmp_path):
            log.error("Failed to extract audio for track %d", track_index)
            return TrackTranscript()

        # Load model if not provided
        if model is None:
            model = _load_whisper_model(model_size)

        # Transcribe with word timestamps
        segments_iter, info = model.transcribe(
            tmp_path,
            word_timestamps=True,
            vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 300},
        )

        words: List[Word] = []
        full_parts: List[str] = []

        for segment in segments_iter:
            if segment.words:
                for w in segment.words:
                    words.append(Word(
                        text=w.word.strip(),
                        start=w.start,
                        end=w.end,
                        confidence=getattr(w, 'probability', 0.0),
                    ))
            text = segment.text.strip()
            if text:
                full_parts.append(text)

        transcript = TrackTranscript(
            words=words,
            full_text=" ".join(full_parts),
            language=info.language,
            duration=info.duration,
        )

        log.info("Track %d: %d words, lang=%s, dur=%.1fs",
                 track_index, len(words), info.language, info.duration)
        return transcript

    except ImportError:
        log.error("faster-whisper not installed. Run: pip install faster-whisper")
        return TrackTranscript()
    except Exception as e:
        log.error("Transcription failed for track %d: %s", track_index, e)
        return TrackTranscript()
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass


# ---------------------------------------------------------------------------
# Reaction event detection
# ---------------------------------------------------------------------------

def _rolling_baseline(rms: List[float], window_sec: float = 30.0, fps: int = _FPS) -> List[float]:
    """Compute rolling median baseline energy."""
    window = int(window_sec * fps)
    n = len(rms)
    baseline = [0.0] * n

    for i in range(n):
        s = max(0, i - window // 2)
        e = min(n, i + window // 2)
        chunk = sorted(rms[s:e])
        baseline[i] = chunk[len(chunk) // 2] if chunk else 0.0

    return baseline


def _find_energy_spikes(
    rms: List[float],
    baseline: List[float],
    multiplier: float = 2.5,
    min_frames: int = 15,
) -> List[Tuple[int, int, float]]:
    """Find contiguous regions where RMS exceeds baseline * multiplier."""
    n = len(rms)
    spikes: List[Tuple[int, int, float]] = []
    in_spike = False
    start = 0
    peak = 0.0

    for i in range(n):
        ratio = rms[i] / max(baseline[i], 1e-6)
        if ratio >= multiplier:
            if not in_spike:
                start = i
                in_spike = True
                peak = ratio
            else:
                peak = max(peak, ratio)
        else:
            if in_spike:
                if (i - start) >= min_frames:
                    spikes.append((start, i, peak))
                in_spike = False
    if in_spike and (n - start) >= min_frames:
        spikes.append((start, n, peak))

    return spikes


def _get_words_in_range(words: List[Word], start: float, end: float) -> List[Word]:
    return [w for w in words if w.start >= start - 0.5 and w.end <= end + 0.5]


def _words_text(words: List[Word]) -> str:
    return " ".join(w.text for w in words)


def _classify_category(text: str, energy_delta: float) -> str:
    """Rule-based reaction category classification."""
    t = text.lower()
    if any(w in t for w in ["no way", "what", "oh my", "holy", "are you kidding"]):
        return "shocked"
    if any(w in t for w in ["lmao", "haha", "lol", "dead", "crying", "stop", "im done"]):
        return "funny"
    if any(w in t for w in ["let's go", "yooo", "fire", "goat", " w "]):
        return "hype"
    if any(w in t for w in ["nah", "wrong", "disagree", "cap", "actually no"]):
        return "disagreement"
    if any(w in t for w in ["called it", "told you", "i knew", "see"]):
        return "vindicated"
    if energy_delta > 4.0:
        return "intense"
    return "reaction"


def detect_events(
    mic_rms: List[float],
    desktop_rms: List[float],
    context: List[str],
    mic_transcript: TrackTranscript,
    desktop_transcript: TrackTranscript,
    fps: int = _FPS,
) -> List[ReactionEvent]:
    """
    Detect reaction events by combining energy spikes, context transitions,
    and transcript analysis.
    """
    n = len(mic_rms)

    # Rolling baseline for mic
    mic_baseline = _rolling_baseline(mic_rms, window_sec=30.0, fps=fps)

    # Find mic energy spikes
    spikes = _find_energy_spikes(mic_rms, mic_baseline, multiplier=2.0, min_frames=int(0.4 * fps))
    log.info("Found %d raw mic energy spikes", len(spikes))

    # Also detect context transitions (desktop → webcam = creator paused to react)
    transitions: List[float] = []
    for i in range(1, n):
        if context[i] == "webcam" and context[i - 1] == "desktop":
            transitions.append(i / fps)

    events: List[ReactionEvent] = []

    for spike_start, spike_end, peak_delta in spikes:
        reaction_start = spike_start / fps
        reaction_end = spike_end / fps

        # Look back up to 15s for setup
        setup_lookback = 15.0
        setup_start = max(0, reaction_start - setup_lookback)

        # Find if there's a context transition near this spike (within 5s before)
        nearby_transition = any(
            reaction_start - 5.0 <= t <= reaction_start + 1.0
            for t in transitions
        )

        # Desktop activity in setup window
        sf = int(setup_start * fps)
        rf = int(reaction_start * fps)
        desktop_in_setup = sum(1 for f in range(sf, min(rf, n)) if context[f] == "desktop")
        setup_total = max(1, rf - sf)
        desktop_ratio = desktop_in_setup / setup_total

        # Transcript excerpts
        setup_words = _get_words_in_range(desktop_transcript.words, setup_start, reaction_start)
        reaction_words = _get_words_in_range(mic_transcript.words, reaction_start, reaction_end)

        setup_text = _words_text(setup_words)[:300]
        reaction_text = _words_text(reaction_words)[:300]

        # Speech rate during reaction
        rx_dur = max(0.1, reaction_end - reaction_start)
        speech_rate = len(reaction_words) / rx_dur

        # Peak frame
        peak_frame = spike_start
        peak_val = 0.0
        for f in range(spike_start, min(spike_end, n)):
            if mic_rms[f] > peak_val:
                peak_val = mic_rms[f]
                peak_frame = f

        # --- Scoring ---
        energy_score = min(peak_delta / 5.0, 1.0)
        setup_score = min(desktop_ratio * 2, 1.0) if desktop_ratio > 0.1 else 0.3
        speech_score = min(speech_rate / 4.0, 1.0)
        text_score = min(len(reaction_text) / 50, 1.0) if reaction_text else 0.2
        transition_bonus = 0.15 if nearby_transition else 0.0

        score = (
            energy_score * 0.35
            + setup_score * 0.20
            + speech_score * 0.15
            + text_score * 0.15
            + transition_bonus
        )

        events.append(ReactionEvent(
            timestamp=peak_frame / fps,
            setup_start=setup_start,
            reaction_start=reaction_start,
            reaction_end=reaction_end,
            energy_delta=peak_delta,
            speech_rate=speech_rate,
            setup_text=setup_text,
            reaction_text=reaction_text,
            score=score,
        ))

    events.sort(key=lambda e: e.score, reverse=True)
    log.info("Scored %d reaction events", len(events))
    return events


# ---------------------------------------------------------------------------
# Candidate generation
# ---------------------------------------------------------------------------

def _merge_nearby(events: List[ReactionEvent], gap: float = 12.0) -> List[ReactionEvent]:
    """Merge events closer than `gap` seconds, keeping the best."""
    if not events:
        return []
    by_time = sorted(events, key=lambda e: e.reaction_start)
    merged = [by_time[0]]
    for ev in by_time[1:]:
        if ev.reaction_start - merged[-1].reaction_end < gap:
            if ev.score > merged[-1].score:
                merged[-1] = ev
        else:
            merged.append(ev)
    return merged


def build_candidates(
    events: List[ReactionEvent],
    total_duration: float,
    min_clip: float = 15.0,
    max_clip: float = 59.0,
    max_count: int = 5,
) -> List[ShortCandidate]:
    """Convert reaction events into short candidates with clip boundaries."""
    merged = _merge_nearby(sorted(events, key=lambda e: e.reaction_start))
    merged.sort(key=lambda e: e.score, reverse=True)

    candidates: List[ShortCandidate] = []
    for i, ev in enumerate(merged[:max_count]):
        # Include setup: up to 10s before reaction
        setup_dur = min(10.0, ev.reaction_start - ev.setup_start)
        clip_start = max(0, ev.reaction_start - setup_dur)
        clip_end = min(total_duration, ev.reaction_end + 2.0)

        # Enforce duration bounds
        dur = clip_end - clip_start
        if dur < min_clip:
            clip_start = max(0, clip_start - (min_clip - dur))
            dur = clip_end - clip_start
        if dur > max_clip:
            clip_start = clip_end - max_clip
            clip_start = max(0, clip_start)
            dur = clip_end - clip_start

        candidates.append(ShortCandidate(
            rank=i + 1,
            clip_start=clip_start,
            clip_end=clip_end,
            duration=round(dur, 1),
            score=ev.score,
            category=_classify_category(ev.reaction_text, ev.energy_delta),
            setup_text=ev.setup_text,
            reaction_text=ev.reaction_text,
            thumbnail_time=ev.timestamp,
        ))

    return candidates


# ---------------------------------------------------------------------------
# Main pipeline
# ---------------------------------------------------------------------------

def analyze_shorts(
    video_path: str,
    mic_track: int = 0,
    desktop_track: int = -1,
    model_size: str = "base",
    max_candidates: int = 5,
) -> Dict[str, Any]:
    """
    Full shorts analysis pipeline.

    Returns:
        {
            success: bool,
            candidates: [...],
            mic_transcript: str,
            desktop_transcript: str,
            stats: {...},
        }
    """
    log.info("=== Shorts analysis starting ===")
    log.info("Video: %s | Mic: %d | Desktop: %d | Model: %s",
             video_path, mic_track, desktop_track, model_size)

    # --- 1. RMS extraction ---
    log.info("[1/5] Extracting mic RMS...")
    mic_rms = _extract_rms_timeline(video_path, mic_track, _FPS)
    if not mic_rms:
        return {"success": False, "error": "Failed to extract mic audio - check track exists and ffmpeg is in PATH"}

    n_frames = len(mic_rms)
    total_duration = n_frames / _FPS
    log.info("Duration: %.1fs (%d frames)", total_duration, n_frames)

    desktop_rms: List[float] = []
    if desktop_track >= 0 and desktop_track != mic_track:
        log.info("[1/5] Extracting desktop RMS...")
        desktop_rms = _extract_rms_timeline(video_path, desktop_track, _FPS)

    # --- 2. Context classification ---
    log.info("[2/5] Classifying context...")
    context = _classify_context(desktop_rms, n_frames)

    webcam_pct = sum(1 for c in context if c == "webcam") / n_frames * 100
    log.info("Context: %.1f%% webcam, %.1f%% desktop", webcam_pct, 100 - webcam_pct)

    # --- 3. Transcription ---
    log.info("[3/5] Loading whisper model (%s)...", model_size)
    try:
        model = _load_whisper_model(model_size)
    except Exception as e:
        return {"success": False, "error": f"Whisper model load failed: {e}"}

    log.info("[3/5] Transcribing mic track...")
    mic_transcript = transcribe_track(video_path, mic_track, model=model)

    desktop_transcript = TrackTranscript()
    if desktop_track >= 0 and desktop_track != mic_track:
        log.info("[3/5] Transcribing desktop track...")
        desktop_transcript = transcribe_track(video_path, desktop_track, model=model)

    # Free model memory
    del model

    # --- 4. LLM Pass 1: Find viral moments from full transcripts ---
    log.info("[4/5] LLM: Analyzing full video for viral moments...")
    llm_candidates = None
    llm_used = False
    try:
        from core.video.shorts_scorer import find_viral_moments_with_llm

        # Build full transcripts with timestamps for LLM
        mic_full = _build_full_transcript_text(mic_transcript)
        desktop_full = _build_full_transcript_text(desktop_transcript)

        llm_candidates = find_viral_moments_with_llm(
            mic_full,
            desktop_full,
            total_duration,
        )

        if llm_candidates:
            llm_used = True
            # Trim to requested count
            llm_candidates = llm_candidates[:max_candidates]
            for c in llm_candidates:
                log.info("  LLM #%d [%.1f-%.1fs] score=%.1f cat=%s | %s | %s",
                         c.rank, c.clip_start, c.clip_end, c.score, c.category,
                         c.title, c.why[:60])
    except Exception as e:
        log.warning("LLM analysis failed, falling back to energy detection: %s", e)

    # --- 5. Fallback: energy-based detection if LLM fails ---
    if not llm_used:
        log.info("[5/5] Using energy-based detection as fallback...")
        events = detect_events(
            mic_rms, desktop_rms, context,
            mic_transcript, desktop_transcript, _FPS,
        )
        energy_candidates = build_candidates(events, total_duration, max_count=max_candidates)
        final_candidates = [c.to_dict() for c in energy_candidates]
        log.info("=== Shorts analysis complete: %d energy-scored candidates ===", len(final_candidates))
    else:
        final_candidates = [c.to_dict() for c in llm_candidates]
        log.info("=== Shorts analysis complete: %d LLM-found viral moments ===", len(final_candidates))

    # Build stats
    events_detected = 0
    if llm_used and llm_candidates:
        events_detected = len(llm_candidates)
    else:
        events_detected = len(events) if 'events' in locals() else 0

    return {
        "success": True,
        "candidates": final_candidates,
        "mic_transcript": mic_transcript.full_text[:5000],
        "desktop_transcript": desktop_transcript.full_text[:5000],
        "llm_used": llm_used,
        "stats": {
            "total_duration": round(total_duration, 2),
            "events_detected": events_detected,
            "candidates_generated": len(final_candidates),
            "mic_words": len(mic_transcript.words),
            "desktop_words": len(desktop_transcript.words),
            "webcam_pct": round(webcam_pct, 1),
            "llm_scored": llm_used,
        },
    }
