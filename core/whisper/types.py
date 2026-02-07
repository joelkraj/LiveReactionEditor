"""
Whisper types and dataclasses.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Literal


@dataclass
class TranscriptSegment:
    """
    A transcribed segment of speech.
    
    Attributes:
        text: Transcribed text content
        start_time: Start time in seconds (relative to audio)
        end_time: End time in seconds
        confidence: Confidence score (-inf to 0, higher is better)
        source: Audio source ('mic' or 'desktop')
        language: Detected language code
    """
    text: str
    start_time: float
    end_time: float
    confidence: float = 0.0
    source: Literal["mic", "desktop"] = "mic"
    language: str = "en"
    
    @property
    def duration(self) -> float:
        """Duration of segment in seconds."""
        return self.end_time - self.start_time
    
    def __str__(self) -> str:
        return f"[{self.start_time:.1f}-{self.end_time:.1f}s] {self.text}"


@dataclass
class WhisperConfig:
    """
    Configuration for Whisper transcription.
    
    Attributes:
        model_size: Model size (tiny, base, small, medium, large-v3)
        device: Device to use ('auto', 'cuda', 'cpu')
        compute_type: Compute type ('float16', 'float32', 'int8')
        language: Language code for transcription
        chunk_duration: Duration of each chunk in seconds
        overlap_duration: Overlap between chunks
        vad_filter: Whether to use Voice Activity Detection
        vad_min_silence: Minimum silence duration for VAD (ms) - mic default
        desktop_vad_filter: Whether to use VAD for desktop audio
        desktop_vad_min_silence: Minimum silence for desktop VAD (ms) - lower = more sensitive
        desktop_vad_threshold: Speech probability threshold for desktop (0.0-1.0, lower = more sensitive)
    """
    model_size: Literal["tiny", "base", "small", "medium", "large-v3"] = "base"
    device: Literal["auto", "cuda", "cpu"] = "auto"
    compute_type: Literal["float16", "float32", "int8"] = "auto"
    language: str = "en"
    chunk_duration: float = 3.0
    overlap_duration: float = 0.5
    vad_filter: bool = True
    vad_min_silence: int = 500  # For mic audio
    # Desktop audio settings - more lenient since desktop has different characteristics
    desktop_vad_filter: bool = True
    desktop_vad_min_silence: int = 300  # Lower = more sensitive to speech gaps
    desktop_vad_threshold: float = 0.3  # Lower = catches more speech (default is 0.5)
    
    def get_compute_type(self, actual_device: str) -> str:
        """Get compute type based on device."""
        if self.compute_type != "auto":
            return self.compute_type
        return "float16" if actual_device == "cuda" else "int8"
    
    def get_vad_params(self, source: str = "mic") -> dict:
        """Get VAD parameters based on audio source."""
        if source == "desktop":
            return {
                "min_silence_duration_ms": self.desktop_vad_min_silence,
                "threshold": self.desktop_vad_threshold,
                "min_speech_duration_ms": 100,  # Catch short speech segments
                "speech_pad_ms": 200,  # Padding around detected speech
            }
        else:
            return {
                "min_silence_duration_ms": self.vad_min_silence,
            }


@dataclass
class WhisperStatus:
    """
    Status of the Whisper transcriber.
    
    Attributes:
        loaded: Whether the model is loaded
        device: Actual device being used
        model_size: Actual model size loaded
        compute_type: Actual compute type
        gpu_available: Whether CUDA GPU is available
    """
    loaded: bool = False
    device: str = "cpu"
    model_size: str = "base"
    compute_type: str = "int8"
    gpu_available: bool = False
    
    def to_dict(self) -> dict:
        return {
            "loaded": self.loaded,
            "device": self.device,
            "model_size": self.model_size,
            "compute_type": self.compute_type,
            "gpu_available": self.gpu_available
        }
