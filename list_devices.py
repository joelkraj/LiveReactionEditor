#!/usr/bin/env python
"""
Audio device enumeration helper for Tauri.
Outputs JSON list of audio devices for the UI.
"""

import json
import sys


def get_audio_devices():
    """Get all audio input devices using sounddevice."""
    try:
        import sounddevice as sd
        
        # Get host APIs to find WASAPI index
        is_windows = sys.platform == "win32"
        wasapi_api_index = -1
        if is_windows:
            for i, api in enumerate(sd.query_hostapis()):
                if "WASAPI" in api['name']:
                    wasapi_api_index = i
                    break

        devices = []
        for i, device in enumerate(sd.query_devices()):
            # On Windows, strictly prefer WASAPI for loopback support and less duplicates
            if is_windows and wasapi_api_index != -1:
                if device['hostapi'] != wasapi_api_index:
                    continue

            is_input = device['max_input_channels'] > 0
            is_output = device['max_output_channels'] > 0
            is_loopback = is_loopback_device(device['name'])
            
            # Include: all input devices, and loopback/virtual cable devices
            if is_input:
                devices.append({
                    "id": str(i),
                    "name": device['name'],
                    "sample_rate": int(device['default_samplerate']),
                    "channels": device['max_input_channels'],
                    "is_loopback": is_loopback,
                    "is_input": True,
                    "is_output": False,
                })
        
        return devices
        
    except ImportError:
        return [{"error": "sounddevice not installed"}]
    except Exception as e:
        return [{"error": str(e)}]


def is_loopback_device(name: str) -> bool:
    """Check if device name indicates loopback/virtual cable capability for desktop audio capture."""
    name_lower = name.lower()
    loopback_keywords = [
        "stereo mix",
        "what u hear",
        "loopback",
        "vb-audio",
        "cable input",   # VB-Cable shows as "CABLE Input"
        "cable output",  # VB-Cable output
        "virtual cable",
        "blackhole",
        "soundflower",
        "voicemeeter",
    ]
    return any(kw in name_lower for kw in loopback_keywords)


def main():
    devices = get_audio_devices()
    
    # Separate by type for easier UI consumption
    # Get detection info
    import sounddevice as sd
    default_input = sd.default.device[0]
    default_output = sd.default.device[1]
    
    platform_info = {
        "os": sys.platform,
        "default_mic_dindex": default_input,
        "default_output_dindex": default_output,
        "requires_setup": False
    }

    # macOS specific checks
    if sys.platform == "darwin":
        has_virtual = any(d.get("is_loopback") for d in devices)
        platform_info["requires_setup"] = not has_virtual
        platform_info["setup_message"] = "To capture desktop audio on macOS, you need a virtual audio driver like BlackHole."
        platform_info["setup_url"] = "https://github.com/ExistentialAudio/BlackHole"

    # For desktop audio, show all input devices but mark loopback ones as recommended
    output = {
        "mic_devices": [d for d in devices if not d.get("is_loopback", False) and "error" not in d],
        "desktop_devices": devices,  # All devices available, frontend will highlight recommended
        "all_devices": devices,
        "platform_info": platform_info
    }
    
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
