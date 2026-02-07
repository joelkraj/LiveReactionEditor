"""
Audio types and dataclasses for LiveReactionEditor.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional, Literal
from enum import Enum
import numpy as np


class DeviceType(Enum):
    """Type of audio device."""
    MICROPHONE = "microphone"
    LOOPBACK = "loopback"          # System/desktop audio
    VIRTUAL = "virtual"            # Virtual audio cable
    UNKNOWN = "unknown"


class Platform(Enum):
    """Operating system platform."""
    WINDOWS = "windows"
    MACOS = "macos"
    LINUX = "linux"
    UNKNOWN = "unknown"


@dataclass
class AudioDevice:
    """
    Represents an audio input device.
    
    Attributes:
        name: Human-readable device name
        index: Device index for sounddevice
        device_type: Type of device (microphone, loopback, virtual)
        sample_rate: Default sample rate
        channels: Number of input channels
        is_default: Whether this is the system default device
        hostapi: Host API name (WASAPI, CoreAudio, etc.)
    """
    name: str
    index: int
    device_type: DeviceType = DeviceType.UNKNOWN
    sample_rate: int = 44100
    channels: int = 2
    is_default: bool = False
    hostapi: str = ""
    
    def __str__(self) -> str:
        type_label = f" [{self.device_type.value}]" if self.device_type != DeviceType.UNKNOWN else ""
        default_label = " (default)" if self.is_default else ""
        return f"{self.name}{type_label}{default_label}"


@dataclass
class AudioChunk:
    """
    A chunk of audio samples with metadata.
    
    Attributes:
        samples: Audio samples as numpy array (float32, mono)
        sample_rate: Sample rate in Hz
        timestamp: Timestamp of chunk start (seconds since capture start)
        source: Source identifier ('mic' or 'desktop')
        duration: Duration in seconds
    """
    samples: np.ndarray
    sample_rate: int
    timestamp: float
    source: Literal["mic", "desktop"]
    duration: float = 0.0
    
    def __post_init__(self):
        if self.duration == 0.0 and len(self.samples) > 0:
            self.duration = len(self.samples) / self.sample_rate


@dataclass
class PlatformAudioInfo:
    """
    Platform-specific audio information.
    
    Attributes:
        platform: Detected operating system
        loopback_available: Whether desktop audio capture is available
        loopback_method: Method used for loopback (e.g., "WASAPI", "BlackHole")
        setup_required: Whether additional setup is needed
        setup_message: Instructions for setup if required
        setup_url: URL for setup instructions
    """
    platform: Platform
    loopback_available: bool = False
    loopback_method: str = ""
    setup_required: bool = False
    setup_message: str = ""
    setup_url: str = ""
    
    def __str__(self) -> str:
        if self.loopback_available:
            return f"Platform: {self.platform.value}, Loopback: {self.loopback_method}"
        else:
            return f"Platform: {self.platform.value}, Loopback: Not available - {self.setup_message}"


@dataclass
class AudioState:
    """
    Current audio state from detection.
    
    Attributes:
        rms: Root mean square amplitude (0.0 to 1.0)
        db: Decibels (negative, 0 = full scale)
        is_active: Whether audio is above silence threshold
        is_spike: Whether a sudden volume increase was detected
        intensity: Intensity level (low, medium, high)
    """
    rms: float = 0.0
    db: float = -96.0
    is_active: bool = False
    is_spike: bool = False
    intensity: Literal["silent", "low", "medium", "high"] = "silent"
    
    @property
    def activity_level(self) -> float:
        """Mapped activity level (0.0 to 1.0)."""
        return min(1.0, self.rms / 0.3)
    
    @classmethod
    def from_rms(cls, rms: float, prev_rms: float = 0.0, 
                 silence_threshold: float = 0.01,
                 spike_ratio: float = 4.0) -> "AudioState":
        """Create AudioState from RMS value."""
        import math
        
        # Calculate dB
        db = 20 * math.log10(max(rms, 1e-10))
        
        # Active detection
        is_active = rms > silence_threshold
        
        # Spike detection
        is_spike = prev_rms > 0 and rms / max(prev_rms, 1e-10) > spike_ratio
        
        # Intensity classification
        if rms < 0.01:
            intensity = "silent"
        elif rms < 0.05:
            intensity = "low"
        elif rms < 0.15:
            intensity = "medium"
        else:
            intensity = "high"
            
        return cls(
            rms=rms,
            db=db,
            is_active=is_active,
            is_spike=is_spike,
            intensity=intensity
        )
