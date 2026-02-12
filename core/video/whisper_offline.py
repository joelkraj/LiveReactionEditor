"""
Offline whisper transcription for the long-form editor.

Runs faster-whisper on the mic track in full-file mode to produce
word-level timestamps.  These are converted to a per-frame boolean
speech timeline that replaces the RMS-based hysteresis detector.

RMS data is still extracted separately (needed for energy weighting,
zoom progression, and burst detection).
"""

from __future__ import annotations

import logging
import os
import subprocess
import tempfile
from dataclasses import dataclass, field
from typing import List, Optional

log = logging.getLogger(__name__)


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
class OfflineTranscript:
    """Full offline transcript for one audio track."""
    words: List[Word] = field(default_factory=list)
    full_text: str = ""
    language: str = "en"
    duration: float = 0.0

    def speech_timeline(self, fps: int, n_frames: int) -> List[bool]:
        """
        Convert word timestamps to a per-frame boolean speech activity list.

        A frame is marked True if any word overlaps with that frame's time
        window.  This produces ground-truth speech detection that is reliable
        regardless of mic gain, room noise, or recording conditions.
        """
        timeline = [False] * n_frames
        for word in self.words:
            start_frame = int(word.start * fps)
            end_frame = int(word.end * fps) + 1  # inclusive
            for f in range(max(0, start_frame), min(n_frames, end_frame)):
                timeline[f] = True
        return timeline

    def to_dict(self) -> dict:
        """Serialise for inclusion in analysis results."""
        return {
            "words": [
                {
                    "text": w.text,
                    "start": round(w.start, 3),
                    "end": round(w.end, 3),
                    "confidence": round(w.confidence, 3),
                }
                for w in self.words
            ],
            "full_text": self.full_text,
            "language": self.language,
            "duration": round(self.duration, 2),
        }


# ---------------------------------------------------------------------------
# Audio extraction helper
# ---------------------------------------------------------------------------

def _extract_audio_to_file(
    video_path: str, track_index: int, output_path: str,
) -> bool:
    """Extract audio track to 16 kHz mono WAV for whisper."""
    cmd = [
        "ffmpeg", "-y", "-i", video_path,
        "-map", f"0:a:{track_index}",
        "-ac", "1", "-ar", "16000",
        "-f", "wav", output_path,
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, timeout=600)
        if result.returncode != 0:
            log.error("ffmpeg audio extract failed: %s",
                      result.stderr.decode()[:500])
        return result.returncode == 0
    except Exception as e:
        log.error("Audio extraction failed: %s", e)
        return False


# ---------------------------------------------------------------------------
# Model loading (GPU → CPU fallback, cached)
# ---------------------------------------------------------------------------

_cached_model = None
_cached_model_size = None
_cuda_failed = False


def _load_whisper_model(model_size: str = "base"):
    """
    Load faster-whisper model with automatic GPU/CPU fallback.
    Caches the model globally so subsequent jobs reuse it instantly.
    """
    global _cached_model, _cached_model_size, _cuda_failed

    if _cached_model is not None and _cached_model_size == model_size:
        log.info("Reusing cached whisper model (size=%s)", model_size)
        return _cached_model

    from faster_whisper import WhisperModel
    import numpy as np

    devices = [("cuda", "float16"), ("cpu", "int8")]
    if _cuda_failed:
        devices = [("cpu", "int8")]

    for device, compute in devices:
        try:
            log.info("Loading whisper: model=%s device=%s compute=%s",
                     model_size, device, compute)
            model = WhisperModel(model_size, device=device,
                                 compute_type=compute)

            # Verify inference actually works
            test_audio = np.zeros(16000, dtype=np.float32)
            list(model.transcribe(test_audio)[0])

            log.info("Whisper model verified on %s", device)
            _cached_model = model
            _cached_model_size = model_size
            return model
        except Exception as e:
            log.warning("Whisper failed on %s: %s", device, e)
            if device == "cuda":
                _cuda_failed = True
                log.info("Falling back to CPU (CUDA disabled for future jobs)...")
                continue
            raise

    raise RuntimeError("Could not load whisper model on any device")


# ---------------------------------------------------------------------------
# Main transcription entry point
# ---------------------------------------------------------------------------

def transcribe_offline(
    video_path: str,
    track_index: int,
    model_size: str = "base",
) -> Optional[OfflineTranscript]:
    """
    Run full-file whisper transcription on one audio track.

    Returns an OfflineTranscript with word-level timestamps, or None on
    failure.  The caller should convert to a speech timeline via
    ``transcript.speech_timeline(fps, n_frames)``.
    """
    log.info("Whisper offline: transcribing track %d (model=%s)...",
             track_index, model_size)

    tmp_path = tempfile.mktemp(suffix=".wav")
    try:
        if not _extract_audio_to_file(video_path, track_index, tmp_path):
            log.error("Failed to extract audio for track %d", track_index)
            return None

        model = _load_whisper_model(model_size)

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
                        confidence=getattr(w, "probability", 0.0),
                    ))
            text = segment.text.strip()
            if text:
                full_parts.append(text)

        transcript = OfflineTranscript(
            words=words,
            full_text=" ".join(full_parts),
            language=info.language,
            duration=info.duration,
        )

        log.info("Whisper offline: %d words, lang=%s, dur=%.1fs",
                 len(words), info.language, info.duration)

        return transcript

    except ImportError:
        log.error("faster-whisper not installed. Run: pip install faster-whisper")
        return None
    except Exception as e:
        log.error("Whisper transcription failed: %s", e)
        return None
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
