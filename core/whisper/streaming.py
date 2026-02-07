"""
Real-time streaming transcription using faster-whisper.
Provides low-latency transcription for live chat generation.
"""

from __future__ import annotations

import logging
from typing import Optional, Callable
import numpy as np

from core.whisper.types import TranscriptSegment, WhisperConfig, WhisperStatus

log = logging.getLogger(__name__)


class WhisperTranscriber:
    """
    Real-time transcription using faster-whisper.
    
    Features:
    - Automatic GPU/CPU fallback
    - Model size adjustment for CPU
    - Overlap handling to avoid word clipping
    - Timestamp alignment with audio chunks
    - Chunked transcription
    
    Usage:
        transcriber = WhisperTranscriber(
            config=WhisperConfig(model_size="base", device="auto")
        )
        transcriber.load()
        
        segment = transcriber.transcribe_chunk(audio_array, source="mic")
        if segment:
            print(segment.text)
    """
    
    def __init__(self, config: Optional[WhisperConfig] = None):
        """
        Initialize the transcriber.
        
        Args:
            config: Whisper configuration
        """
        self.config = config or WhisperConfig()
        self._model = None
        self._status = WhisperStatus()
        self._on_transcript: Optional[Callable[[TranscriptSegment], None]] = None
        
    def load(self) -> WhisperStatus:
        """
        Load the Whisper model.
        
        Returns:
            WhisperStatus with load results
        """
        # Check CUDA availability
        try:
            import torch
            cuda_available = torch.cuda.is_available()
        except ImportError:
            cuda_available = False
            log.debug("PyTorch not installed, assuming no CUDA")
            
        self._status.gpu_available = cuda_available
        
        # Determine device
        if self.config.device == "auto":
            actual_device = "cuda" if cuda_available else "cpu"
        elif self.config.device == "cuda" and not cuda_available:
            log.warning("CUDA requested but unavailable, falling back to CPU")
            actual_device = "cpu"
        else:
            actual_device = self.config.device
            
        # Compute type
        compute_type = self.config.get_compute_type(actual_device)
        
        # Model size adjustment for CPU (large models too slow for real-time)
        model_size = self.config.model_size
        if actual_device == "cpu" and model_size in ("medium", "large-v3"):
            log.warning(f"Model '{model_size}' too slow for real-time on CPU, using 'base'")
            model_size = "base"
            
        log.info(f"Loading Whisper: model={model_size}, device={actual_device}, compute={compute_type}")
        
        try:
            from faster_whisper import WhisperModel
            
            self._model = WhisperModel(
                model_size,
                device=actual_device,
                compute_type=compute_type
            )
            
            self._status = WhisperStatus(
                loaded=True,
                device=actual_device,
                model_size=model_size,
                compute_type=compute_type,
                gpu_available=cuda_available
            )
            
            log.info(f"Whisper model loaded: {self._status.to_dict()}")
            
        except ImportError:
            log.error("faster-whisper not installed. Run: pip install faster-whisper")
            raise
        except Exception as e:
            log.error(f"Failed to load Whisper model: {e}")
            raise
            
        return self._status
    
    def transcribe_chunk(
        self,
        audio: np.ndarray,
        source: str = "mic",
        chunk_timestamp: float = 0.0
    ) -> Optional[TranscriptSegment]:
        """
        Transcribe an audio chunk.
        
        Args:
            audio: Audio samples (float32, 16kHz, mono)
            source: Audio source identifier ('mic' or 'desktop')
            chunk_timestamp: Timestamp of chunk start (for alignment)
            
        Returns:
            TranscriptSegment if speech detected, None otherwise
        """
        if self._model is None:
            log.warning("Model not loaded, call load() first")
            return None
            
        if len(audio) < 1600:  # Minimum 100ms at 16kHz
            return None
            
        try:
            # Get source-specific VAD settings
            # Desktop audio (YouTube, video content) - DISABLE VAD
            # VAD is designed for clean speech, not mixed video audio with music/effects
            if source == "desktop":
                use_vad = False  # Disable VAD for desktop - let Whisper transcribe everything
                vad_params = None
                log.info(f"Desktop transcription: VAD DISABLED")
            else:
                # Mic audio - use VAD to filter silence
                use_vad = getattr(self.config, 'vad_filter', True)
                vad_params = {
                    "min_silence_duration_ms": getattr(self.config, 'vad_min_silence', 500),
                }
                log.info(f"Mic transcription: VAD enabled={use_vad}")
            
            # Run transcription with VAD
            segments, info = self._model.transcribe(
                audio,
                language=self.config.language,
                vad_filter=use_vad,
                vad_parameters=vad_params
            )
            
            # Combine all segments
            text_parts = []
            total_confidence = 0.0
            count = 0
            start_time = chunk_timestamp
            end_time = chunk_timestamp
            
            for segment in segments:
                text = segment.text.strip()
                if text:
                    text_parts.append(text)
                    total_confidence += segment.avg_logprob
                    if count == 0:
                        start_time = chunk_timestamp + segment.start
                    end_time = chunk_timestamp + segment.end
                    count += 1
                    
            if not text_parts:
                return None
                
            text = " ".join(text_parts)
            
            result = TranscriptSegment(
                text=text,
                start_time=start_time,
                end_time=end_time,
                confidence=total_confidence / count if count > 0 else 0.0,
                source=source,
                language=info.language if hasattr(info, 'language') else self.config.language
            )
            
            # Call callback if registered
            if self._on_transcript:
                self._on_transcript(result)
                
            return result
            
        except Exception as e:
            log.error(f"Transcription error: {e}")
            return None
    
    def set_callback(self, callback: Callable[[TranscriptSegment], None]) -> None:
        """Set callback for new transcripts."""
        self._on_transcript = callback
    
    def unload(self) -> None:
        """Unload the model and free resources."""
        self._model = None
        self._status = WhisperStatus()
        log.info("Whisper model unloaded")
    
    @property
    def is_loaded(self) -> bool:
        """Whether the model is loaded."""
        return self._model is not None
    
    @property
    def status(self) -> WhisperStatus:
        """Get current status."""
        return self._status


# Backwards compatible alias
StreamingTranscriber = WhisperTranscriber
