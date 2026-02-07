"""
Audio pipeline that orchestrates capture, buffering, detection, and transcription.
Main entry point for live audio processing.
"""

from __future__ import annotations

import asyncio
import logging
import threading
from typing import Optional, Callable, Dict, Any
from dataclasses import dataclass

from core.audio.types import AudioChunk, AudioState
from core.audio.capture import AudioCapture, get_platform_audio_info
from core.audio.ringbuffer import RingBuffer
from core.audio.detector import AudioDetector
from core.whisper.streaming import WhisperTranscriber
from core.whisper.types import TranscriptSegment, WhisperConfig

log = logging.getLogger(__name__)


@dataclass
class PipelineConfig:
    """Configuration for the audio pipeline."""
    # Audio capture
    mic_device: Optional[str] = None
    desktop_device: Optional[str] = None
    sample_rate: int = 16000
    
    # Ring buffer
    buffer_duration_sec: float = 30.0
    
    # Whisper
    whisper_model: str = "base"
    whisper_device: str = "auto"
    whisper_language: str = "en"
    chunk_duration_sec: float = 3.0
    overlap_sec: float = 0.5
    
    # Detector
    silence_threshold_db: float = -40.0
    spike_threshold_db: float = 6.0


class AudioPipeline:
    """
    Orchestrates audio capture, buffering, detection, and transcription.
    
    Components:
    - AudioCapture (one instance, captures both mic and desktop)
    - RingBuffer (two instances, one per source)
    - AudioDetector (two instances, one per source)
    - WhisperTranscriber (two instances, one per source)
    
    Events:
    - on_transcript(source, segment): New transcript available
    - on_state_change(source, state): Audio state changed
    
    Usage:
        pipeline = AudioPipeline(config)
        pipeline.on_transcript = lambda src, seg: print(f"[{src}] {seg.text}")
        pipeline.on_state_change = lambda src, state: print(f"[{src}] {state.intensity}")
        
        await pipeline.start()
        # ... later
        await pipeline.stop()
    """
    
    def __init__(self, config: Optional[PipelineConfig] = None):
        """
        Initialize the audio pipeline.
        
        Args:
            config: Pipeline configuration
        """
        self.config = config or PipelineConfig()
        
        # Components
        self._capture: Optional[AudioCapture] = None
        self._mic_buffer: Optional[RingBuffer] = None
        self._desktop_buffer: Optional[RingBuffer] = None
        self._mic_detector: Optional[AudioDetector] = None
        self._desktop_detector: Optional[AudioDetector] = None
        self._mic_transcriber: Optional[WhisperTranscriber] = None
        self._desktop_transcriber: Optional[WhisperTranscriber] = None
        
        # State
        self._running = False
        self._last_transcribe_time: Dict[str, float] = {"mic": 0.0, "desktop": 0.0}
        
        # Callbacks
        self.on_transcript: Optional[Callable[[str, TranscriptSegment], None]] = None
        self.on_state_change: Optional[Callable[[str, AudioState], None]] = None
        
        # Async lock for thread safety
        self._lock = threading.Lock()
        
    def _create_components(self) -> None:
        """Create all pipeline components."""
        cfg = self.config
        
        # Capture
        self._capture = AudioCapture(
            mic_device=cfg.mic_device,
            desktop_device=cfg.desktop_device,
            sample_rate=cfg.sample_rate
        )
        
        # Buffers
        self._mic_buffer = RingBuffer(
            duration_seconds=cfg.buffer_duration_sec,
            sample_rate=cfg.sample_rate
        )
        self._desktop_buffer = RingBuffer(
            duration_seconds=cfg.buffer_duration_sec,
            sample_rate=cfg.sample_rate
        )
        
        # Detectors
        self._mic_detector = AudioDetector(
            silence_threshold_db=cfg.silence_threshold_db,
            spike_threshold_db=cfg.spike_threshold_db,
            sample_rate=cfg.sample_rate
        )
        self._desktop_detector = AudioDetector(
            silence_threshold_db=cfg.silence_threshold_db,
            spike_threshold_db=cfg.spike_threshold_db,
            sample_rate=cfg.sample_rate
        )
        
        # Transcribers
        whisper_config = WhisperConfig(
            model_size=cfg.whisper_model,
            device=cfg.whisper_device,
            language=cfg.whisper_language,
            chunk_duration=cfg.chunk_duration_sec,
            overlap_duration=cfg.overlap_sec
        )
        
        self._mic_transcriber = WhisperTranscriber(config=whisper_config)
        self._desktop_transcriber = WhisperTranscriber(config=whisper_config)
        
    def _on_audio_chunk(self, chunk: AudioChunk) -> None:
        """Handle incoming audio chunk from capture."""
        import time
        
        source = chunk.source
        
        # Get appropriate components
        if source == "mic":
            buffer = self._mic_buffer
            detector = self._mic_detector
            transcriber = self._mic_transcriber
        else:
            buffer = self._desktop_buffer
            detector = self._desktop_detector
            transcriber = self._desktop_transcriber
            
        if buffer is None or detector is None:
            return
            
        # Push to buffer
        buffer.push(chunk.samples, timestamp=chunk.timestamp)
        
        # Detect audio state
        state = detector.analyze(chunk.samples)
        
        # Emit state change
        if self.on_state_change:
            try:
                self.on_state_change(source, state)
            except Exception as e:
                log.error(f"Error in on_state_change callback: {e}")
        
        # Check if we should transcribe
        now = time.time()
        last_time = self._last_transcribe_time.get(source, 0.0)
        
        if now - last_time >= self.config.chunk_duration_sec:
            self._transcribe_chunk(source, buffer, transcriber)
            self._last_transcribe_time[source] = now
    
    def _transcribe_chunk(
        self,
        source: str,
        buffer: RingBuffer,
        transcriber: WhisperTranscriber
    ) -> None:
        """Transcribe a chunk from the buffer."""
        if not transcriber.is_loaded:
            return
            
        # Get chunk with overlap
        chunk, overlap_samples = buffer.get_with_overlap(
            duration_sec=self.config.chunk_duration_sec,
            overlap_sec=self.config.overlap_sec
        )
        
        if len(chunk.samples) == 0:
            return
            
        # Transcribe
        segment = transcriber.transcribe_chunk(
            audio=chunk.samples,
            source=source,
            chunk_timestamp=chunk.start_time
        )
        
        if segment and segment.text.strip():
            # Emit transcript
            if self.on_transcript:
                try:
                    self.on_transcript(source, segment)
                except Exception as e:
                    log.error(f"Error in on_transcript callback: {e}")
    
    async def start(self) -> None:
        """Start the audio pipeline."""
        log.info("Starting audio pipeline")
        
        # Create components
        self._create_components()
        
        # Load transcribers
        log.info("Loading Whisper models...")
        try:
            self._mic_transcriber.load()
            # Desktop can share the model or load separately
            # For now, we load both (they may share underlying weights)
            self._desktop_transcriber.load()
        except Exception as e:
            log.error(f"Failed to load Whisper: {e}")
            log.info("Continuing without transcription")
        
        # Start capture
        self._capture.start(on_audio=self._on_audio_chunk)
        
        self._running = True
        log.info("Audio pipeline started")
        
        # Log platform info
        info = get_platform_audio_info()
        log.info(f"Platform audio: {info}")
        
    async def stop(self) -> None:
        """Stop the audio pipeline."""
        log.info("Stopping audio pipeline")
        self._running = False
        
        if self._capture:
            self._capture.stop()
            
        if self._mic_transcriber:
            self._mic_transcriber.unload()
        if self._desktop_transcriber:
            self._desktop_transcriber.unload()
            
        log.info("Audio pipeline stopped")
    
    @property
    def is_running(self) -> bool:
        """Whether the pipeline is running."""
        return self._running
    
    def get_status(self) -> Dict[str, Any]:
        """Get pipeline status."""
        return {
            "running": self._running,
            "capture": self._capture.get_status() if self._capture else None,
            "mic_transcriber": self._mic_transcriber.status.to_dict() if self._mic_transcriber else None,
            "desktop_transcriber": self._desktop_transcriber.status.to_dict() if self._desktop_transcriber else None,
            "mic_buffer_duration": self._mic_buffer.duration if self._mic_buffer else 0,
            "desktop_buffer_duration": self._desktop_buffer.duration if self._desktop_buffer else 0,
        }
    
    def get_recent_audio(self, source: str, duration_sec: float = 5.0) -> Optional[Any]:
        """Get recent audio from a buffer."""
        buffer = self._mic_buffer if source == "mic" else self._desktop_buffer
        if buffer:
            return buffer.get_last(duration_sec)
        return None
