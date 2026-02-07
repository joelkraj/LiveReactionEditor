# OBS Browser Source Testing Checklist

## Setup

1. **Add Browser Source in OBS**:
   - Sources → Add → Browser
   - URL: `http://localhost:8082/overlay` (or your configured port)
   - Width: 400, Height: 600 (recommended)
   - Check "Shutdown source when not visible"

2. **Verify Transparent Background**:
   - Background should NOT show (no white/black box)
   - Only chat messages should be visible

---

## Basic Rendering Tests

- [ ] Chat messages render correctly
- [ ] Username colors display properly
- [ ] Message fade-in animation works
- [ ] Old messages scroll off correctly
- [ ] Font renders correctly (using web-safe fonts)

---

## WebSocket Connection Tests

### Initial Connection
- [ ] "Connecting..." status shown briefly on load
- [ ] "Connected" status auto-hides after 3 seconds
- [ ] Chat messages appear when server sends them

### Reconnection
- [ ] "Reconnecting..." shown when server stops
- [ ] Automatic reconnection attempts (exponential backoff)
- [ ] Connection restores when server restarts
- [ ] No duplicate messages after reconnect

### Edge Cases
- [ ] OBS restart: overlay reconnects automatically
- [ ] Scene switch: overlay maintains connection
- [ ] 30+ minute session: no memory leaks or disconnects

---

## Transparency Verification

### Visual Check
- [ ] No background visible behind messages
- [ ] Chat messages have semi-transparent background
- [ ] Username text is readable

### OBS Settings
- [ ] "Shutdown source when not visible" works
- [ ] "Refresh cache of current page" clears properly

---

## Performance Tests

### CPU Usage
- [ ] OBS CPU usage acceptable with overlay active
- [ ] No performance degradation over time

### Memory Usage
- [ ] Memory usage stays stable during long sessions
- [ ] Old messages properly garbage collected

---

## Stress Tests

### High Message Volume
- [ ] 10+ messages per second handled smoothly
- [ ] No visual glitches or stuttering
- [ ] Oldest messages removed correctly

### Long Sessions
- [ ] 1 hour session: no issues
- [ ] 3+ hour session: stable performance

---

## OBS Version Compatibility

- [ ] Tested on OBS 29.x
- [ ] Tested on OBS 30.x
- [ ] Tested on OBS 31.x (if available)

---

## Known Issues

*Document any issues discovered during testing here.*

1. ...

---

## Sign-Off

- **Tester**: _______________
- **Date**: _______________
- **OBS Version**: _______________
- **Platform**: Windows / macOS / Linux
