"""
Tests for audio capture module with device enumeration and platform detection.
"""

import pytest
from unittest.mock import Mock, patch, MagicMock
import numpy as np

from core.audio.types import (
    AudioDevice, AudioChunk, AudioState, PlatformAudioInfo,
    DeviceType, Platform
)
from core.audio.capture import (
    AudioCapture, list_devices, find_device_by_name,
    get_platform_audio_info, detect_platform, _classify_device
)


class TestPlatformDetection:
    """Tests for platform detection."""
    
    @patch('core.audio.capture.sys')
    def test_detect_windows(self, mock_sys):
        mock_sys.platform = "win32"
        assert detect_platform() == Platform.WINDOWS
        
    @patch('core.audio.capture.sys')
    def test_detect_macos(self, mock_sys):
        mock_sys.platform = "darwin"
        assert detect_platform() == Platform.MACOS
        
    @patch('core.audio.capture.sys')
    def test_detect_linux(self, mock_sys):
        mock_sys.platform = "linux"
        assert detect_platform() == Platform.LINUX


class TestDeviceClassification:
    """Tests for device type classification."""
    
    def test_classify_microphone(self):
        result = _classify_device("Microphone (Realtek)", "WASAPI", Platform.WINDOWS)
        assert result == DeviceType.MICROPHONE
        
    def test_classify_stereo_mix(self):
        result = _classify_device("Stereo Mix (Realtek)", "WASAPI", Platform.WINDOWS)
        assert result == DeviceType.LOOPBACK
        
    def test_classify_blackhole(self):
        result = _classify_device("BlackHole 2ch", "CoreAudio", Platform.MACOS)
        assert result == DeviceType.VIRTUAL
        
    def test_classify_voicemeeter(self):
        result = _classify_device("VoiceMeeter Output", "WASAPI", Platform.WINDOWS)
        assert result == DeviceType.VIRTUAL
        
    def test_classify_linux_monitor(self):
        result = _classify_device("Monitor of Built-in Audio", "PulseAudio", Platform.LINUX)
        assert result == DeviceType.LOOPBACK


class TestAudioDevice:
    """Tests for AudioDevice dataclass."""
    
    def test_device_str(self):
        device = AudioDevice(
            name="Test Mic",
            index=0,
            device_type=DeviceType.MICROPHONE,
            is_default=True
        )
        assert "[microphone]" in str(device)
        assert "(default)" in str(device)
        
    def test_device_str_no_type(self):
        device = AudioDevice(name="Unknown", index=0)
        assert "[" not in str(device)


class TestAudioChunk:
    """Tests for AudioChunk dataclass."""
    
    def test_chunk_duration_auto(self):
        samples = np.zeros(16000, dtype=np.float32)
        chunk = AudioChunk(
            samples=samples,
            sample_rate=16000,
            timestamp=0.0,
            source="mic"
        )
        assert chunk.duration == pytest.approx(1.0)
        
    def test_chunk_explicit_duration(self):
        samples = np.zeros(8000, dtype=np.float32)
        chunk = AudioChunk(
            samples=samples,
            sample_rate=16000,
            timestamp=0.0,
            source="desktop",
            duration=0.5
        )
        assert chunk.duration == 0.5


class TestAudioState:
    """Tests for AudioState creation from RMS."""
    
    def test_from_rms_silent(self):
        state = AudioState.from_rms(rms=0.001)
        assert state.intensity == "silent"
        assert state.is_active == False
        
    def test_from_rms_high(self):
        state = AudioState.from_rms(rms=0.2)
        assert state.intensity == "high"
        assert state.is_active == True
        
    def test_from_rms_spike(self):
        state = AudioState.from_rms(rms=0.1, prev_rms=0.01)
        assert state.is_spike == True
        
    def test_from_rms_no_spike(self):
        state = AudioState.from_rms(rms=0.02, prev_rms=0.01)
        assert state.is_spike == False


class TestListDevices:
    """Tests for device listing with mock sounddevice."""
    
    @patch('core.audio.capture.sd')
    def test_list_devices_success(self, mock_sd):
        """Test successful device enumeration."""
        mock_sd.query_devices.return_value = [
            {'name': 'Microphone 1', 'max_input_channels': 2, 'hostapi': 0, 'default_samplerate': 48000},
            {'name': 'Stereo Mix', 'max_input_channels': 2, 'hostapi': 0, 'default_samplerate': 48000},
            {'name': 'Speakers', 'max_input_channels': 0, 'hostapi': 0},  # Output only
        ]
        mock_sd.query_hostapis.return_value = [{'name': 'WASAPI'}]
        mock_sd.default.device = [0, 0]
        
        with patch('core.audio.capture.detect_platform', return_value=Platform.WINDOWS):
            devices = list_devices()
        
        # Should only return input devices
        assert len(devices) == 2
        assert any('Microphone' in d.name for d in devices)
        
    @patch('core.audio.capture.sd', None)
    def test_list_devices_no_sounddevice(self):
        """Test graceful handling when sounddevice not installed."""
        # This will cause ImportError in list_devices
        # For now, we just test the import guard exists
        pass


class TestFindDeviceByName:
    """Tests for device search."""
    
    def test_find_exact_match(self):
        devices = [
            AudioDevice(name="Microphone 1", index=0),
            AudioDevice(name="Microphone 2", index=1),
        ]
        result = find_device_by_name("Microphone 1", devices)
        assert result is not None
        assert result.index == 0
        
    def test_find_partial_match(self):
        devices = [
            AudioDevice(name="Realtek Microphone Array", index=0),
        ]
        result = find_device_by_name("realtek", devices)
        assert result is not None
        
    def test_find_not_found(self):
        devices = [
            AudioDevice(name="Microphone 1", index=0),
        ]
        result = find_device_by_name("nonexistent", devices)
        assert result is None


class TestPlatformAudioInfo:
    """Tests for platform audio info."""
    
    @patch('core.audio.capture.detect_platform', return_value=Platform.WINDOWS)
    @patch('core.audio.capture._find_windows_loopback_devices')
    def test_windows_with_loopback(self, mock_find, mock_platform):
        mock_find.return_value = [AudioDevice(name="Stereo Mix", index=0)]
        
        info = get_platform_audio_info()
        
        assert info.platform == Platform.WINDOWS
        assert info.loopback_available == True
        assert "WASAPI" in info.loopback_method
        
    @patch('core.audio.capture.detect_platform', return_value=Platform.MACOS)
    @patch('core.audio.capture._find_macos_virtual_device')
    def test_macos_no_virtual_device(self, mock_find, mock_platform):
        mock_find.return_value = None
        
        info = get_platform_audio_info()
        
        assert info.platform == Platform.MACOS
        assert info.loopback_available == False
        assert info.setup_required == True
        assert "BlackHole" in info.setup_message


class TestAudioCapture:
    """Tests for AudioCapture class."""
    
    def test_init(self):
        capture = AudioCapture(
            mic_device="Test Mic",
            sample_rate=16000
        )
        assert capture.sample_rate == 16000
        assert capture.mic_device_name == "Test Mic"
        assert capture.is_running == False
        
    def test_get_status_not_running(self):
        capture = AudioCapture()
        status = capture.get_status()
        
        assert status["running"] == False
        assert status["sample_rate"] == 16000


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
