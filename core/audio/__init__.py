# Audio Module
"""
Audio capture and analysis for LiveReactionEditor.
- types.py: AudioDevice, AudioChunk, AudioState dataclasses
- capture.py: Live mic/desktop audio capture with platform detection
- ringbuffer.py: Rolling audio buffers
- detector.py: RMS, silence, spikes, activity detection
"""

from core.audio.types import (
    AudioDevice,
    AudioChunk,
    AudioState,
    PlatformAudioInfo,
    DeviceType,
    Platform,
)
from core.audio.capture import (
    AudioCapture,
    list_devices,
    find_device_by_name,
    get_platform_audio_info,
    detect_platform,
)
from core.audio.ringbuffer import RingBuffer
from core.audio.detector import AudioDetector

__all__ = [
    # Types
    "AudioDevice",
    "AudioChunk",
    "AudioState",
    "PlatformAudioInfo",
    "DeviceType",
    "Platform",
    # Capture
    "AudioCapture",
    "list_devices",
    "find_device_by_name",
    "get_platform_audio_info",
    "detect_platform",
    # Analysis
    "RingBuffer",
    "AudioDetector",
]
