"""
Audio analysis and detection with hysteresis.
Calculates RMS, detects silence, spikes, and activity patterns.
"""

from __future__ import annotations

import math
import numpy as np
from dataclasses import dataclass
from typing import Optional, Literal

from core.audio.types import AudioState


def calculate_rms(audio: np.ndarray) -> float:
    """
    Calculate RMS (root mean square) of audio samples.
    
    Args:
        audio: Audio samples (float32)
        
    Returns:
        RMS value (0.0 to ~1.0 for normalized audio)
    """
    if len(audio) == 0:
        return 0.0
    return float(np.sqrt(np.mean(audio.astype(np.float64) ** 2)))


def rms_to_db(rms: float) -> float:
    """
    Convert RMS to decibels (dBFS).
    
    Args:
        rms: RMS value
        
    Returns:
        Decibels (0 dB = full scale, negative values)
    """
    return 20 * math.log10(max(rms, 1e-10))


def db_to_linear(db: float) -> float:
    """
    Convert decibels to linear amplitude.
    
    Args:
        db: Decibels (dBFS)
        
    Returns:
        Linear amplitude
    """
    return 10 ** (db / 20)


class AudioDetector:
    """
    Analyzes audio for volume, silence, and activity detection.
    
    Features:
    - RMS and dB calculation
    - Silence detection with configurable threshold (dBFS)
    - Spike detection (sudden volume increases)
    - Activity state with hysteresis to avoid flapping
    - Intensity classification (silent/low/medium/high)
    
    Usage:
        detector = AudioDetector(
            silence_threshold_db=-40,
            spike_threshold_db=6,
            hysteresis_db=3.0
        )
        state = detector.analyze(audio_chunk)
        if state.is_spike:
            trigger_zoom()
    """
    
    def __init__(
        self,
        silence_threshold_db: float = -40.0,
        spike_threshold_db: float = 6.0,
        hysteresis_db: float = 3.0,
        sample_rate: int = 16000,
    ):
        """
        Initialize the audio detector.
        
        Args:
            silence_threshold_db: Below this is silence (dBFS)
            spike_threshold_db: dB increase considered a spike
            hysteresis_db: Hysteresis band to prevent flapping
            sample_rate: Sample rate in Hz
        """
        self.silence_threshold_db = silence_threshold_db
        self.spike_threshold_db = spike_threshold_db
        self.hysteresis_db = hysteresis_db
        self.sample_rate = sample_rate
        
        # Convert thresholds to linear
        self._silence_threshold = db_to_linear(silence_threshold_db)
        self._active_threshold = db_to_linear(silence_threshold_db + hysteresis_db)
        self._spike_ratio = db_to_linear(spike_threshold_db)
        
        # State
        self._prev_rms: float = 0.0
        self._prev_db: float = -96.0
        self._is_active: bool = False
        
    def analyze(self, audio: np.ndarray) -> AudioState:
        """
        Analyze an audio chunk and return state.
        
        Args:
            audio: Audio samples (float32, mono)
            
        Returns:
            AudioState with current detection results
        """
        if len(audio) == 0:
            return AudioState(
                rms=0.0,
                db=-96.0,
                is_active=False,
                is_spike=False,
                intensity="silent"
            )
        
        # Calculate RMS and dB
        rms = calculate_rms(audio)
        db = rms_to_db(rms)
        peak = float(np.max(np.abs(audio)))
        
        # Activity detection with hysteresis
        if self._is_active:
            # Currently active: need to drop below silence threshold to become inactive
            is_active = rms >= self._silence_threshold
        else:
            # Currently inactive: need to exceed active threshold to become active
            is_active = rms >= self._active_threshold
        self._is_active = is_active
        
        # Spike detection (sudden increase from previous)
        is_spike = False
        if self._prev_rms > 0:
            ratio = rms / self._prev_rms
            if ratio >= self._spike_ratio:
                is_spike = True
                
        # Intensity classification based on dB
        if db < -50:
            intensity = "silent"
        elif db < -35:
            intensity = "low"
        elif db < -20:
            intensity = "medium"
        else:
            intensity = "high"
            
        # Update state
        self._prev_rms = rms
        self._prev_db = db
        
        return AudioState(
            rms=rms,
            db=db,
            is_active=is_active,
            is_spike=is_spike,
            intensity=intensity
        )
    
    def reset(self) -> None:
        """Reset the detector state."""
        self._prev_rms = 0.0
        self._prev_db = -96.0
        self._is_active = False
    
    @property
    def is_active(self) -> bool:
        """Current activity state."""
        return self._is_active


# Legacy compatibility
@dataclass
class AudioMetrics:
    """Legacy metrics dataclass for backwards compatibility."""
    rms: float
    peak: float
    is_silent: bool
    is_spike: bool
    activity_level: float
    
    @classmethod
    def from_audio_state(cls, state: AudioState, peak: float = 0.0) -> "AudioMetrics":
        """Create from AudioState."""
        return cls(
            rms=state.rms,
            peak=peak,
            is_silent=not state.is_active,
            is_spike=state.is_spike,
            activity_level=min(1.0, state.rms / 0.3)
        )
