"""
Live audio capture using sounddevice.
Captures mic and desktop audio streams for real-time processing.
Supports Windows (WASAPI loopback) and macOS (virtual audio devices).
"""

from __future__ import annotations

import sys
import logging
import threading
from typing import Callable, Optional, List, Dict, Any
import numpy as np

from core.audio.types import AudioDevice, AudioChunk, PlatformAudioInfo, DeviceType, Platform

log = logging.getLogger(__name__)


def detect_platform() -> Platform:
    """Detect the current operating system platform."""
    if sys.platform == "win32":
        return Platform.WINDOWS
    elif sys.platform == "darwin":
        return Platform.MACOS
    elif sys.platform.startswith("linux"):
        return Platform.LINUX
    return Platform.UNKNOWN


def get_platform_audio_info() -> PlatformAudioInfo:
    """
    Get platform-specific audio information including loopback availability.
    
    Returns:
        PlatformAudioInfo with details about desktop audio capture support.
    """
    platform = detect_platform()
    
    if platform == Platform.WINDOWS:
        # Windows has native WASAPI loopback
        loopback_devices = _find_windows_loopback_devices()
        if loopback_devices:
            return PlatformAudioInfo(
                platform=platform,
                loopback_available=True,
                loopback_method="WASAPI Loopback",
                setup_required=False
            )
        else:
            return PlatformAudioInfo(
                platform=platform,
                loopback_available=False,
                loopback_method="",
                setup_required=True,
                setup_message="Enable 'Stereo Mix' in Sound settings, or install VB-Audio Virtual Cable",
                setup_url="https://docs.livereactioneditor.com/windows-audio-setup"
            )
            
    elif platform == Platform.MACOS:
        # macOS requires virtual audio device
        virtual_device = _find_macos_virtual_device()
        if virtual_device:
            return PlatformAudioInfo(
                platform=platform,
                loopback_available=True,
                loopback_method=virtual_device.name,
                setup_required=False
            )
        else:
            return PlatformAudioInfo(
                platform=platform,
                loopback_available=False,
                loopback_method="",
                setup_required=True,
                setup_message="Install BlackHole for desktop audio capture: https://existential.audio/blackhole/",
                setup_url="https://docs.livereactioneditor.com/mac-audio-setup"
            )
            
    elif platform == Platform.LINUX:
        # Linux typically uses PulseAudio/PipeWire monitors
        return PlatformAudioInfo(
            platform=platform,
            loopback_available=True,
            loopback_method="PulseAudio/PipeWire Monitor",
            setup_required=False,
            setup_message="Use a monitor source from pavucontrol or similar"
        )
        
    return PlatformAudioInfo(
        platform=platform,
        loopback_available=False,
        setup_required=True,
        setup_message="Desktop audio capture not supported on this platform"
    )


def list_devices() -> List[AudioDevice]:
    """
    List all available audio input devices.
    
    Returns:
        List of AudioDevice objects with device information.
    """
    try:
        import sounddevice as sd
    except ImportError:
        log.error("sounddevice not installed. Run: pip install sounddevice")
        return []
    
    devices = []
    platform = detect_platform()
    
    try:
        all_devices = sd.query_devices()
        hostapis = sd.query_hostapis()
        default_input = sd.default.device[0]
        
        # Find WASAPI host API index on Windows for preferred device selection
        wasapi_api_index = -1
        if platform == Platform.WINDOWS:
            for api_i, api in enumerate(hostapis):
                if "WASAPI" in api['name']:
                    wasapi_api_index = api_i
                    break
        
        for i, d in enumerate(all_devices):
            is_windows = platform == Platform.WINDOWS
            is_wasapi = "WASAPI" in (hostapis[d['hostapi']]['name'] if d['hostapi'] < len(hostapis) else "")
            
            # On Windows, strictly prefer WASAPI to match UI device list
            # and avoid opening MME/DirectSound versions of the same device
            if is_windows and wasapi_api_index != -1:
                if d['hostapi'] != wasapi_api_index:
                    continue
            
            is_input = d['max_input_channels'] > 0
            is_output = d['max_output_channels'] > 0
            
            # For loopback, we need an input device (Stereo Mix) OR a WASAPI output device
            if not is_input and not (is_windows and is_wasapi and is_output):
                continue
                
            # Get host API name
            hostapi_idx = d.get('hostapi', 0)
            hostapi_name = hostapis[hostapi_idx]['name'] if hostapi_idx < len(hostapis) else ""
            
            # Determine device type
            device_type = _classify_device(d['name'], hostapi_name, platform)
            
            # If it's a Windows output device on WASAPI, it's a loopback source
            if is_windows and is_wasapi and is_output and not is_input:
                device_type = DeviceType.LOOPBACK

            channels = d['max_input_channels'] if is_input else d['max_output_channels']

            device = AudioDevice(
                name=d['name'],
                index=i,
                device_type=device_type,
                sample_rate=int(d.get('default_samplerate', 44100)),
                channels=channels,
                is_default=(i == default_input),
                hostapi=hostapi_name
            )
            devices.append(device)
            
    except Exception as e:
        log.error(f"Failed to enumerate devices: {e}")
        
    return devices


def _classify_device(name: str, hostapi: str, platform: Platform) -> DeviceType:
    """Classify a device by its name and host API."""
    name_lower = name.lower()
    
    # Virtual audio devices
    virtual_keywords = ['blackhole', 'soundflower', 'loopback', 'vb-audio', 
                       'virtual', 'voicemeeter', 'cable']
    if any(kw in name_lower for kw in virtual_keywords):
        return DeviceType.VIRTUAL
    
    # Windows loopback
    if platform == Platform.WINDOWS:
        loopback_keywords = ['stereo mix', 'what u hear', 'wave out', 'loopback']
        if any(kw in name_lower for kw in loopback_keywords):
            return DeviceType.LOOPBACK
    
    # Linux monitor sources
    if platform == Platform.LINUX:
        if 'monitor' in name_lower:
            return DeviceType.LOOPBACK
    
    # Default to microphone for input devices
    return DeviceType.MICROPHONE


def _find_windows_loopback_devices() -> List[AudioDevice]:
    """Find Windows loopback/stereo mix devices."""
    devices = list_devices()
    return [d for d in devices if d.device_type in (DeviceType.LOOPBACK, DeviceType.VIRTUAL)]


def _find_macos_virtual_device() -> Optional[AudioDevice]:
    """Find a virtual audio device on macOS (BlackHole, etc.)."""
    devices = list_devices()
    for d in devices:
        if d.device_type == DeviceType.VIRTUAL:
            return d
    return None


def find_device_by_name(name: str, devices: Optional[List[AudioDevice]] = None) -> Optional[AudioDevice]:
    """
    Find a device by name (case-insensitive partial match).
    
    Args:
        name: Device name or partial name to search for
        devices: Optional pre-fetched device list
        
    Returns:
        AudioDevice if found, None otherwise
    """
    if devices is None:
        devices = list_devices()
        
    name_lower = name.lower()
    
    # First try exact match
    for d in devices:
        if d.name.lower() == name_lower:
            return d
            
    # Then try partial match
    for d in devices:
        if name_lower in d.name.lower():
            return d
            
    return None


class AudioCapture:
    """
    Captures audio from microphone and desktop audio devices.
    
    Features:
    - Platform-specific device detection
    - Callback-based streaming (non-blocking)
    - Configurable sample rate
    - Automatic mono conversion
    
    Usage:
        capture = AudioCapture(
            mic_device="Microphone (Realtek)",
            desktop_device="Stereo Mix",
            sample_rate=16000
        )
        
        def handle_audio(chunk: AudioChunk):
            print(f"Got {chunk.duration:.2f}s from {chunk.source}")
            
        capture.start(on_audio=handle_audio)
        # ... later
        capture.stop()
    """
    
    def __init__(
        self,
        mic_device: Optional[str] = None,
        desktop_device: Optional[str] = None,
        sample_rate: int = 16000,
        chunk_duration: float = 0.1,
        channels: int = 1,
    ):
        """
        Initialize audio capture.
        
        Args:
            mic_device: Microphone device name (None = default)
            desktop_device: Desktop/loopback device name (None = auto-detect)
            sample_rate: Target sample rate (default 16kHz for Whisper)
            chunk_duration: Duration of each audio chunk in seconds
            channels: Number of channels to capture (1 = mono)
        """
        self.mic_device_name = mic_device
        self.desktop_device_name = desktop_device
        self.sample_rate = sample_rate
        self.chunk_duration = chunk_duration
        self.channels = channels
        
        self._mic_device: Optional[AudioDevice] = None
        self._desktop_device: Optional[AudioDevice] = None
        self._streams: List[Any] = []
        self._running = False
        self._on_audio: Optional[Callable[[AudioChunk], None]] = None
        self._start_time = 0.0
        self._lock = threading.Lock()
        
    def _resolve_devices(self) -> None:
        """Resolve device names to AudioDevice objects."""
        devices = list_devices()
        
        # Resolve mic device
        if self.mic_device_name:
            self._mic_device = find_device_by_name(self.mic_device_name, devices)
            if not self._mic_device:
                log.warning(f"Mic device '{self.mic_device_name}' not found")
        else:
            # Use default input device
            defaults = [d for d in devices if d.is_default and d.device_type == DeviceType.MICROPHONE]
            if defaults:
                self._mic_device = defaults[0]
            elif devices:
                # Fallback to first mic-type device
                mics = [d for d in devices if d.device_type == DeviceType.MICROPHONE]
                if mics:
                    self._mic_device = mics[0]
                    
        # Resolve desktop device
        if self.desktop_device_name:
            self._desktop_device = find_device_by_name(self.desktop_device_name, devices)
            if not self._desktop_device:
                log.warning(f"Desktop device '{self.desktop_device_name}' not found")
            # Verify it has input channels
            elif self._desktop_device.channels == 0:
                log.warning(f"Desktop device '{self._desktop_device.name}' has 0 input channels, searching for alternative")
                self._desktop_device = None
        
        # If no desktop device yet, auto-detect
        if not self._desktop_device:
            # Priority 1: Elgato virtual input devices (Personal Mix, Broadcast Mix)
            elgato_inputs = [d for d in devices 
                           if 'elgato' in d.name.lower() 
                           and d.channels > 0 
                           and any(x in d.name.lower() for x in ['personal mix', 'broadcast mix', 'chat mix'])]
            if elgato_inputs:
                self._desktop_device = elgato_inputs[0]
                log.info(f"Auto-selected Elgato input: {self._desktop_device.name}")
            else:
                # Priority 2: Virtual audio devices with input channels
                virtual_inputs = [d for d in devices 
                                 if d.device_type == DeviceType.VIRTUAL 
                                 and d.channels > 0]
                if virtual_inputs:
                    self._desktop_device = virtual_inputs[0]
                else:
                    # Priority 3: Any loopback with channels (legacy stereo mix)
                    loopback = [d for d in devices 
                               if d.device_type == DeviceType.LOOPBACK 
                               and d.channels > 0]
                    if loopback:
                        self._desktop_device = loopback[0]
                
        log.info(f"Mic device: {self._mic_device}")
        log.info(f"Desktop device: {self._desktop_device}")
        
    def start(self, on_audio: Callable[[AudioChunk], None]) -> None:
        """
        Start capturing audio from configured devices.
        
        Args:
            on_audio: Callback function called with each AudioChunk
        """
        import time
        
        try:
            import sounddevice as sd
        except ImportError:
            log.error("sounddevice not installed")
            raise
            
        self._on_audio = on_audio
        self._resolve_devices()
        self._start_time = time.time()
        
        chunk_samples = int(self.sample_rate * self.chunk_duration)
        
        # Start mic stream
        if self._mic_device:
            try:
                # On Windows WASAPI, open at native device rate to avoid
                # "invalid sample rate" errors, then resample in callback
                mic_channels = self._mic_device.channels
                mic_rate = int(self._mic_device.sample_rate) if sys.platform == "win32" else self.sample_rate
                
                log.info(f"Opening mic device: {self._mic_device.name} ({mic_channels}ch, {mic_rate}Hz)")
                
                mic_stream = sd.InputStream(
                    device=self._mic_device.index,
                    samplerate=mic_rate,
                    channels=mic_channels,
                    blocksize=int(mic_rate * self.chunk_duration),
                    callback=lambda indata, frames, time_info, status: 
                        self._audio_callback(indata, frames, time_info, status, "mic")
                )
                mic_stream.start()
                self._streams.append(mic_stream)
                log.info(f"Started mic capture: {self._mic_device.name} at {mic_rate}Hz, {mic_channels}ch")
            except Exception as e:
                log.error(f"Failed to start mic capture: {e}")
                import traceback
                log.debug(traceback.format_exc())
                
        # Start desktop stream
        if self._desktop_device:
            try:
                import sounddevice as sd
                
                # Use device's stored channels and sample rate
                desktop_channels = self._desktop_device.channels
                desktop_rate = int(self._desktop_device.sample_rate) if sys.platform == "win32" else self.sample_rate
                
                log.info(f"Opening desktop device: {self._desktop_device.name} ({desktop_channels}ch, {desktop_rate}Hz)")
                
                desktop_stream = sd.InputStream(
                    device=self._desktop_device.index,
                    samplerate=desktop_rate,
                    channels=desktop_channels,
                    blocksize=int(desktop_rate * self.chunk_duration),
                    callback=lambda indata, frames, time_info, status:
                        self._audio_callback(indata, frames, time_info, status, "desktop")
                )
                desktop_stream.start()
                self._streams.append(desktop_stream)
                log.info(f"Started desktop capture: {self._desktop_device.name} at {desktop_rate}Hz, {desktop_channels}ch")
                    
            except Exception as e:
                log.error(f"Failed to start desktop capture: {e}")
                import traceback
                log.debug(traceback.format_exc())
                
        self._running = len(self._streams) > 0
        
        if not self._running:
            log.error("No audio streams started")
        else:
            log.info(f"Audio capture started with {len(self._streams)} stream(s)")
            
    def _audio_callback(self, indata, frames, time_info, status, source: str) -> None:
        """Internal callback for sounddevice streams."""
        import time
        
        if status:
            log.debug(f"Audio status ({source}): {status}")
            
        if self._on_audio is None:
            return
            
        # Convert to mono float32
        audio = indata.copy()
        if audio.ndim > 1:
            audio = audio.mean(axis=1)
        audio = audio.astype(np.float32).flatten()
        
        # DEBUG: Log desktop audio levels occasionally
        if source == "desktop":
            rms = np.sqrt(np.mean(audio ** 2))
            if rms > 0.001:  # Only log if there's actual audio
                log.info(f"Desktop callback: RMS={rms:.4f}, frames={frames}")
        
        # Resample if needed — both mic and desktop may open at native
        # device rate on Windows, so resample to target rate (16kHz)
        current_rate = self.sample_rate
        if sys.platform == "win32":
            if source == "mic" and self._mic_device:
                current_rate = int(self._mic_device.sample_rate)
            elif source == "desktop" and self._desktop_device:
                current_rate = int(self._desktop_device.sample_rate)
        
        if current_rate != self.sample_rate:
            # Simple linear resampling using numpy
            from scipy import signal
            num_samples = int(len(audio) * self.sample_rate / current_rate)
            audio = signal.resample(audio, num_samples).astype(np.float32)
        
        # Calculate timestamp
        timestamp = time.time() - self._start_time
        
        chunk = AudioChunk(
            samples=audio,
            sample_rate=self.sample_rate,
            timestamp=timestamp,
            source=source
        )
        
        try:
            self._on_audio(chunk)
        except Exception as e:
            log.error(f"Error in audio callback: {e}")
            
    def stop(self) -> None:
        """Stop all audio capture streams."""
        log.info("Stopping audio capture")
        self._running = False
        
        for stream in self._streams:
            try:
                stream.stop()
                stream.close()
            except Exception as e:
                log.debug(f"Error stopping stream: {e}")
                
        self._streams.clear()
        
    @property
    def is_running(self) -> bool:
        """Whether capture is currently running."""
        return self._running
    
    @property
    def mic_device(self) -> Optional[AudioDevice]:
        """Currently configured mic device."""
        return self._mic_device
    
    @property
    def desktop_device(self) -> Optional[AudioDevice]:
        """Currently configured desktop device."""
        return self._desktop_device
    
    def get_status(self) -> Dict[str, Any]:
        """Get current capture status."""
        return {
            "running": self._running,
            "mic": str(self._mic_device) if self._mic_device else None,
            "desktop": str(self._desktop_device) if self._desktop_device else None,
            "sample_rate": self.sample_rate,
            "stream_count": len(self._streams)
        }
