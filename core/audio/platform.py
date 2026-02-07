"""
Cross-platform audio device detection and handling.
Handles differences between Windows (WASAPI) and macOS (CoreAudio).
"""

from __future__ import annotations

import sys
import logging
from dataclasses import dataclass
from typing import List, Optional

log = logging.getLogger(__name__)


@dataclass
class AudioDevice:
    """Represents an audio input device."""
    name: str
    index: int
    is_loopback: bool = False
    sample_rate: int = 44100
    channels: int = 2


def detect_platform() -> str:
    """Detect the current platform."""
    if sys.platform == "win32":
        return "windows"
    elif sys.platform == "darwin":
        return "macos"
    elif sys.platform.startswith("linux"):
        return "linux"
    return "unknown"


def get_audio_devices() -> List[AudioDevice]:
    """Get list of available audio input devices."""
    # TODO: Implement with sounddevice
    return []


def get_loopback_devices() -> List[AudioDevice]:
    """
    Get list of loopback/desktop audio devices.
    
    Windows: WASAPI loopback, Stereo Mix, What U Hear
    macOS: BlackHole, Loopback, Soundflower
    """
    platform = detect_platform()
    
    if platform == "windows":
        return _get_windows_loopback_devices()
    elif platform == "macos":
        return _get_macos_loopback_devices()
    else:
        log.warning(f"Loopback detection not implemented for {platform}")
        return []


def _get_windows_loopback_devices() -> List[AudioDevice]:
    """Get Windows loopback devices."""
    try:
        import sounddevice as sd
        devices = sd.query_devices()
        loopback = []
        
        for i, d in enumerate(devices):
            name_lower = d['name'].lower()
            if any(term in name_lower for term in ['loopback', 'stereo mix', 'what u hear']):
                loopback.append(AudioDevice(
                    name=d['name'],
                    index=i,
                    is_loopback=True,
                    sample_rate=int(d.get('default_samplerate', 44100)),
                    channels=d.get('max_input_channels', 2)
                ))
        
        return loopback
    except ImportError:
        log.warning("sounddevice not installed")
        return []


def _get_macos_loopback_devices() -> List[AudioDevice]:
    """
    Get macOS virtual audio devices for desktop capture.
    Requires user to install BlackHole, Loopback, or Soundflower.
    """
    try:
        import sounddevice as sd
        devices = sd.query_devices()
        virtual_drivers = ['blackhole', 'loopback', 'soundflower']
        loopback = []
        
        for i, d in enumerate(devices):
            name_lower = d['name'].lower()
            if any(v in name_lower for v in virtual_drivers):
                loopback.append(AudioDevice(
                    name=d['name'],
                    index=i,
                    is_loopback=True,
                    sample_rate=int(d.get('default_samplerate', 44100)),
                    channels=d.get('max_input_channels', 2)
                ))
        
        return loopback
    except ImportError:
        log.warning("sounddevice not installed")
        return []


@dataclass
class LoopbackStatus:
    """Status of loopback audio availability."""
    available: bool
    device: Optional[AudioDevice] = None
    message: str = ""
    help_url: str = ""


def check_loopback_status() -> LoopbackStatus:
    """
    Check if desktop audio capture is available.
    Returns status with help message if not available.
    """
    platform = detect_platform()
    devices = get_loopback_devices()
    
    if devices:
        return LoopbackStatus(
            available=True,
            device=devices[0],
            message=f"Using {devices[0].name}"
        )
    
    if platform == "windows":
        return LoopbackStatus(
            available=False,
            message="No loopback device found. Enable 'Stereo Mix' in Sound settings, "
                    "or install VB-Audio Virtual Cable.",
            help_url="https://docs.livereactioneditor.com/windows-audio-setup"
        )
    elif platform == "macos":
        return LoopbackStatus(
            available=False,
            message="Desktop audio capture requires BlackHole. "
                    "Install from: https://existential.audio/blackhole/",
            help_url="https://docs.livereactioneditor.com/mac-audio-setup"
        )
    else:
        return LoopbackStatus(
            available=False,
            message=f"Desktop audio capture not supported on {platform}"
        )
