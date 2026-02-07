# Analysis System Handoff

## Overview

The analysis system determines **what to cut** (silence removal) and **when/how to zoom** (engagement tactics). This document explains exactly how cuts and zooms are calculated and applied.

---

## Table of Contents

1. [Cut Determination](#cut-determination)
2. [Zoom System](#zoom-system)
3. [Trigger Detection (Engagement Tactics)](#trigger-detection)
4. [Export Pipeline](#export-pipeline)
5. [Key Files & Code Snippets](#key-files)
6. [Current Limitations](#current-limitations)

---

## Cut Determination

### How Silence is Detected

Cuts are based on **audio silence detection** using RMS (Root Mean Square) analysis.

**File:** `core/video/analyzer.py`

```python
class OfflineAnalyzer:
    def __init__(
        self,
        sample_rate_hz: float = 10.0,        # 10 samples per second
        silence_threshold_db: float = -40.0,  # Below this = silence
        min_silence_duration: float = 0.5,    # Must be silent for 0.5s minimum
        hysteresis_db: float = 3.0,           # Prevents flapping
    ):
```

### Detection Process

1. **Extract audio tracks** from video (mic + desktop)
2. **Calculate RMS** at 10 Hz (every 100ms)
3. **Convert RMS to dB** using: `dB = 20 * log10(RMS)`
4. **Mark silence** when BOTH mic AND desktop are below threshold
5. **Group silence intervals** that meet minimum duration

```python
def _find_silence_intervals(self, rms_timeline, threshold_db, min_duration):
    for timestamp, mic_rms, desktop_rms in rms_timeline:
        mic_db = rms_to_db(mic_rms)
        desktop_db = rms_to_db(desktop_rms)
        
        is_silence = mic_db < threshold_db and desktop_db < threshold_db
        
        if is_silence:
            if silence_start is None:
                silence_start = timestamp
        else:
            if silence_start is not None:
                duration = timestamp - silence_start
                if duration >= min_duration:
                    intervals.append((silence_start, timestamp))
                silence_start = None
```

### How Cuts are Generated

**File:** `editor_api.py` → `analyze()` function

```python
# Generate cut segments from silence intervals
cuts = []
segments = []
last_end = 0.0

for start, end in result.silence_intervals:
    if start > last_end:
        # Keep segment before silence
        cuts.append({"start": last_end, "end": start, "keep": True})
        segments.append({"start": last_end, "end": start, "scale": 1.0})
    
    # Cut the silence
    cuts.append({"start": start, "end": end, "keep": False})
    last_end = end

# Add final segment if needed
if last_end < result.duration:
    cuts.append({"start": last_end, "end": result.duration, "keep": True})
    segments.append({"start": last_end, "end": result.duration, "scale": 1.0})
```

### Cut Decision Logic

| Condition | Action |
|-----------|--------|
| Mic AND Desktop below -40 dB for ≥0.5s | **CUT** (remove) |
| Mic OR Desktop above -40 dB | **KEEP** |
| Silence duration < 0.5s | **KEEP** (too short to cut) |

---

## Zoom System

### Zoom Types

**IMPORTANT:** The system uses **INSTANT "SNAP" ZOOMS only** - NOT animated zooms.

| Zoom Type | Description | When Used |
|-----------|-------------|-----------|
| `crop + scale` | Crop region, then upscale to 1920x1080 | All zooms |
| **NO** `zoompan` | Not used (too slow) | Never |
| **NO** animated transitions | Instant cuts between zoom levels | Never |

**File:** `core/video/zoom.py`

```python
class ZoomTarget(Enum):
    WEBCAM = "webcam"     # Zoom on reactor's face
    DESKTOP = "desktop"   # Zoom on desktop content (capped)
    FULL = "full"         # Full frame (no zoom)
```

### When Zooms are Applied

Zooms are triggered by **audio spikes** (sudden volume increases):

```python
class ZoomConfig:
    max_zoom: float = 2.0           # Maximum zoom level for webcam
    desktop_max_zoom: float = 1.2   # Capped zoom when desktop visible
    spike_threshold: float = 0.15   # RMS threshold for zoom trigger
    min_zoom_duration: float = 0.5  # Minimum time at a zoom level
    max_zoom_duration: float = 5.0  # Maximum duration before returning
    trigger_cooldown: float = 4.0   # Maintain desktop state after trigger
```

### Zoom Intensity Calculation

Zoom intensity is **proportional to mic RMS**:

```python
for timestamp, mic_rms, desktop_rms in analysis.rms_timeline:
    # Check for spike (zoom trigger)
    if mic_rms >= self.config.spike_threshold:
        intensity = min(1.0, mic_rms / 0.3)  # Normalize to 0-1
        scale = 1.0 + (max_zoom - 1.0) * intensity  # 1.0x to 2.0x
        
        # Duration inversely proportional to intensity
        # Louder = shorter zoom, quieter = longer zoom
        duration = max_zoom_duration - (
            intensity * (max_zoom_duration - min_zoom_duration)
        )
```

**Example:**
- `mic_rms = 0.15` (threshold) → `intensity = 0.5` → `scale = 1.5x` → `duration = 2.75s`
- `mic_rms = 0.30` → `intensity = 1.0` → `scale = 2.0x` → `duration = 0.5s`

### Crop Calculation

Zoom is implemented as **crop + scale**, NOT animated zoompan:

```python
def _calculate_crop(self, target: ZoomTarget, scale: float):
    if target == ZoomTarget.WEBCAM and self.webcam_region:
        # Center on webcam face
        center_x = self.webcam_region.x + self.webcam_region.width // 2
        center_y = self.webcam_region.y + self.webcam_region.height // 2
        
        # Calculate crop size (smaller crop = more zoom)
        crop_w = int(self.video_width / scale)   # e.g., 1920/2.0 = 960
        crop_h = int(self.video_height / scale)  # e.g., 1080/2.0 = 540
        
        # Center crop on webcam, clamped to frame bounds
        crop_x = max(0, min(center_x - crop_w // 2, self.video_width - crop_w))
        crop_y = max(0, min(center_y - crop_h // 2, self.video_height - crop_h))
        
        return crop_x, crop_y, crop_w, crop_h
```

### NO RMS-Animated Zoom

**The system does NOT animate zoom to RMS.** Each zoom is:
1. Triggered by a spike (threshold crossing)
2. Applied as an instant crop change
3. Held for a duration based on intensity
4. Returns to base zoom instantly

---

## Trigger Detection

### Purpose: Desktop Visibility

Trigger detection ensures the **desktop content stays visible** when the reactor is discussing it. When a trigger is detected, zoom is **capped at 1.2x** instead of the full 2.0x.

**File:** `core/video/triggers.py`

### Trigger Phrases (100+ built-in)

**HIGH confidence triggers:**
```python
"look at", "look at this", "see this", "watch this",
"check out", "on screen", "right here", "right there",
"oh my god look", "wait wait wait", "rewind", "go back"
```

**MEDIUM confidence triggers:**
```python
"this part", "here we go", "there it is", "this guy",
"the background", "his face", "the text", "the caption"
```

**LOW confidence triggers:**
```python
"so basically", "you can tell", "pay attention to",
"it says", "according to", "no way", "bro what"
```

### State Machine: REACTION vs DESKTOP

```python
def _is_desktop_active(self, timestamp, desktop_rms, threshold, triggers):
    # Desktop audio above threshold?
    if desktop_rms >= threshold:
        return True  # Keep desktop visible
    
    # Trigger phrase within cooldown period?
    for trigger in triggers:
        time_since = timestamp - trigger.timestamp
        if 0 <= time_since < self.config.trigger_cooldown:  # 4 seconds
            return True  # Keep desktop visible
    
    return False
```

### Zoom Capping During Desktop State

```python
for timestamp, mic_rms, desktop_rms in analysis.rms_timeline:
    desktop_active = self._is_desktop_active(...)
    
    if desktop_active:
        max_zoom = 1.2   # CAPPED - keep desktop visible
        target = ZoomTarget.DESKTOP
    else:
        max_zoom = 2.0   # FULL zoom allowed
        target = ZoomTarget.WEBCAM
```

---

## Export Pipeline

### FFmpeg Filter for Cuts + Zooms

**File:** `editor_api.py` → `export_video()`

The export builds an FFmpeg `filter_complex` with:

1. **Trim** each kept segment
2. **Crop** if zoom > 1.0
3. **Scale** back to original resolution
4. **Concat** all segments

```python
for i, seg in enumerate(segments):
    start = seg["start"]
    end = seg["end"]
    scale = seg.get("scale", 1.0)
    
    # Trim segment
    filter_parts.append(
        f"[0:v]trim=start={start}:end={end},setpts=PTS-STARTPTS"
    )
    
    # Apply zoom if needed
    if scale > 1.0 and webcam_region:
        cx = webcam_region["x"] + webcam_region["w"] // 2
        cy = webcam_region["y"] + webcam_region["h"] // 2
        crop_w = int(video.width / scale)
        crop_h = int(video.height / scale)
        crop_x = max(0, min(cx - crop_w // 2, video.width - crop_w))
        crop_y = max(0, min(cy - crop_h // 2, video.height - crop_h))
        
        filter_parts[-1] += f",crop={crop_w}:{crop_h}:{crop_x}:{crop_y}"
        filter_parts[-1] += f",scale={video.width}:{video.height}"
    
    filter_parts[-1] += f"[v{i}]"
    
    # Audio trim
    filter_parts.append(
        f"[0:a]atrim=start={start}:end={end},asetpts=PTS-STARTPTS[a{i}]"
    )

# Concat all
filter_complex = ";".join(filter_parts)
filter_complex += f";{''.join(inputs)}concat=n={n}:v=1:a=1[outv][outa]"
```

### Example FFmpeg Command

```bash
ffmpeg -y -i input.mp4 \
  -filter_complex "
    [0:v]trim=start=0:end=5,setpts=PTS-STARTPTS[v0];
    [0:a]atrim=start=0:end=5,asetpts=PTS-STARTPTS[a0];
    [0:v]trim=start=8:end=15,setpts=PTS-STARTPTS,crop=960:540:480:270,scale=1920:1080[v1];
    [0:a]atrim=start=8:end=15,asetpts=PTS-STARTPTS[a1];
    [v0][a0][v1][a1]concat=n=2:v=1:a=1[outv][outa]
  " \
  -map "[outv]" -map "[outa]" \
  -c:v libx264 -preset medium -crf 23 \
  -c:a aac -b:a 192k \
  output.mp4
```

---

## Key Files

| File | Purpose |
|------|---------|
| `core/video/analyzer.py` | RMS timeline, silence detection |
| `core/audio/detector.py` | RMS calculation, spike detection, intensity classification |
| `core/video/zoom.py` | Zoom engine, crop calculation, state machine |
| `core/video/triggers.py` | Desktop trigger phrase detection |
| `core/video/types.py` | Data structures (CutSegment, ZoomSegment, etc.) |
| `core/video/edit_plan.py` | Combines cuts + zooms into export plan |
| `core/video/exporter.py` | FFmpeg command builder |
| `editor_api.py` | Main API orchestrating everything |

---

## Current Limitations

### 1. Zoom Segments Currently Unused in Export
The current `analyze()` function returns segments with `scale: 1.0` for all. The zoom generation is implemented but **not wired up** in the analysis pipeline.

```python
# Current (always 1.0):
segments.append({"start": last_end, "end": start, "scale": 1.0})

# To enable zooms, would need:
zoom_engine = ZoomEngine(webcam_region=region)
zooms = zoom_engine.generate_zooms(result, triggers)
# Then merge zooms with segments
```

### 2. No Transcript for Trigger Detection
Trigger detection requires a transcript. Currently no speech-to-text is integrated, so trigger phrases are **not detected**.

### 3. Single Webcam Region
The system assumes a single webcam region. The new hybrid system (implemented separately) allows multiple regions but zoom logic hasn't been updated for it yet.

### 4. No RMS-Animated Zooms
By design - zooms are instant crops, not animated. If animated zooms are desired, would need to implement `zoompan` filter with keyframes.

---

## Summary: What Actually Happens

### Current Flow

1. **Load video** → Extract audio tracks
2. **Analyze** → Calculate RMS at 10 Hz, find silence intervals
3. **Generate cuts** → Mark silent periods for removal
4. **Segments** → All have `scale: 1.0` (NO zoom currently applied)
5. **Export** → FFmpeg trims and concatenates kept segments

### Complete Flow (If Zooms Enabled)

1. **Load video** → Extract audio, detect webcam region
2. **Analyze** → RMS timeline, silence intervals, spike timestamps
3. **Detect triggers** → Scan transcript for desktop references
4. **Generate cuts** → Silent periods marked for removal
5. **Generate zooms** → Spikes trigger zooms, triggers cap zoom to 1.2x
6. **Build edit plan** → Combine cuts + zooms
7. **Export** → FFmpeg applies trim + crop + scale + concat

---

## Data Structures

### CutSegment
```python
@dataclass
class CutSegment:
    start: float        # Start time in seconds
    end: float          # End time in seconds
    keep: bool = True   # True = keep, False = remove
    reason: str = ""    # Why cut/kept
```

### ZoomSegment
```python
@dataclass
class ZoomSegment:
    start: float           # Start time
    end: float             # End time
    target: str = "webcam" # "webcam" | "desktop" | "full"
    scale: float = 1.0     # 1.0 = no zoom, 2.0 = 2x zoom
    crop_x: int = 0        # Crop region
    crop_y: int = 0
    crop_w: int = 1920
    crop_h: int = 1080
```

### AnalysisResult
```python
@dataclass
class AnalysisResult:
    duration: float                          # Video duration
    rms_timeline: List[tuple]                # (timestamp, mic_rms, desktop_rms)
    silence_intervals: List[tuple]           # (start, end) tuples
    spike_timestamps: List[float]            # When spikes occurred
    activity_changes: List[tuple]            # (timestamp, is_active)
    sample_rate_hz: float = 10.0             # 10 samples per second
```

---

## Next Steps to Enable Full Zoom System

1. **Wire up ZoomEngine in analyze():**
   ```python
   from core.video.zoom import ZoomEngine, WebcamRegion
   
   region = WebcamRegion(x=..., y=..., width=..., height=...)
   engine = ZoomEngine(webcam_region=region)
   zooms = engine.generate_zooms(result, triggers)
   ```

2. **Integrate speech-to-text for trigger detection:**
   - Add Whisper transcription
   - Pass transcript to TriggerDetector
   - Use triggers in zoom generation

3. **Merge zooms with cut segments:**
   - Apply zoom scale to each kept segment based on overlapping zoom segments
