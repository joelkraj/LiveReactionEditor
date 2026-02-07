# Cross-Platform Audio Testing Checklist

## Windows Testing

### WASAPI Microphone Capture
- [ ] Microphone appears in device list
- [ ] Audio capture works at 16kHz
- [ ] Audio capture works at 48kHz
- [ ] Multiple microphones can be enumerated

### Desktop Audio (Loopback)
- [ ] Stereo Mix detected (if enabled in Sound settings)
- [ ] VB-Cable detected (if installed)
- [ ] Desktop audio captures correctly
- [ ] No echo/feedback issues

### Device Handling
- [ ] Device enumeration shows all connected devices
- [ ] Hot-plug: New device appears when connected
- [ ] Hot-plug: Removed device handled gracefully
- [ ] Error message shown on device disconnect

---

## macOS Testing

### CoreAudio Microphone Capture
- [ ] Built-in microphone works
- [ ] External USB microphone detected
- [ ] Audio capture works at 44.1kHz
- [ ] Audio capture works at 48kHz

### Virtual Audio Drivers
- [ ] BlackHole detected (if installed)
- [ ] Loopback by Rogue Amoeba detected (if installed)
- [ ] Soundflower detected (if installed)
- [ ] Setup wizard shown if no virtual driver found

### Device Handling
- [ ] Setup instructions display correctly
- [ ] Help URL links work
- [ ] Hot-plug: Device added during session
- [ ] Hot-plug: Device removed during session

---

## Linux Testing

### PulseAudio/PipeWire
- [ ] Monitor sources detected
- [ ] `pactl list short sources` shows expected devices
- [ ] Audio capture works from monitor source

---

## Sample Rate Handling
- [ ] 44.1kHz device works correctly
- [ ] 48kHz device works correctly
- [ ] Sample rate mismatch handled (automatic resampling)
- [ ] No audio artifacts from resampling

---

## Error Handling
- [ ] Device disconnect shows user-friendly message
- [ ] Automatic reconnection attempts on device plug-in
- [ ] Graceful degradation (app continues without audio)
- [ ] Clear error logging for debugging

---

## Performance
- [ ] Audio latency < 100ms
- [ ] No buffer underruns during normal operation
- [ ] CPU usage acceptable during capture
