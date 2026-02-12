"""
Whisper transcription for Shorts Factory clips.

Extracts word-level timestamps from the mic audio track of a clip.
Reuses the faster-whisper model loading from the long-form editor
but scoped to a clip's time range for efficiency.

Output: list of {word, start, end} dicts used by the subtitle engine.
"""

from __future__ import annotations

import logging
import os
import subprocess
import tempfile
from typing import Dict, List, Optional, Any

log = logging.getLogger(__name__)


def _extract_clip_audio(
    video_path: str,
    mic_track: int,
    start: float,
    duration: float,
    output_path: str,
) -> bool:
    """Extract mic audio for a specific clip range to 16 kHz mono WAV."""
    cmd = [
        "ffmpeg", "-y",
        "-ss", str(start),
        "-t", str(duration),
        "-i", video_path,
        "-map", f"0:a:{mic_track}",
        "-ac", "1", "-ar", "16000",
        "-f", "wav", output_path,
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, timeout=120)
        if result.returncode != 0:
            log.error("ffmpeg clip audio extract failed: %s",
                      result.stderr.decode(errors="replace")[:500])
        return result.returncode == 0
    except Exception as e:
        log.error("Clip audio extraction failed: %s", e)
        return False


def transcribe_clip(
    video_path: str,
    clip_start: float,
    clip_end: float,
    mic_track: int = 0,
    model_size: str = "base",
) -> Optional[List[Dict[str, Any]]]:
    """
    Transcribe a single clip and return word-level timestamps.

    Returns list of dicts: [{word, start, end}, ...] where times are
    relative to the clip start (0-based). Returns None on failure.
    """
    duration = clip_end - clip_start
    if duration <= 0:
        return None

    log.info("Transcribing clip [%.1f-%.1f] (%.1fs)...", clip_start, clip_end, duration)

    tmp_path = tempfile.mktemp(suffix=".wav")
    try:
        if not _extract_clip_audio(video_path, mic_track, clip_start, duration, tmp_path):
            log.error("Failed to extract clip audio")
            return None

        # Reuse the long-form whisper model loader (GPU/CPU fallback + caching)
        from core.video.whisper_offline import _load_whisper_model

        model = _load_whisper_model(model_size)

        segments_iter, info = model.transcribe(
            tmp_path,
            word_timestamps=True,
            vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 300},
        )

        words: List[Dict[str, Any]] = []
        for segment in segments_iter:
            if segment.words:
                for w in segment.words:
                    text = w.word.strip()
                    if not text:
                        continue
                    words.append({
                        "word": text,
                        "start": round(w.start, 3),
                        "end": round(w.end, 3),
                    })

        log.info("Transcribed %d words for clip [%.1f-%.1f]", len(words), clip_start, clip_end)
        return words

    except ImportError:
        log.error("faster-whisper not installed. Run: pip install faster-whisper")
        return None
    except Exception as e:
        log.error("Clip transcription failed: %s", e)
        return None
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
