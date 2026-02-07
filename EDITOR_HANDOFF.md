# Editor Tab - Comprehensive Handoff Document

## Overview

The Editor tab is a video editing workflow for reaction videos. It automates:
1. **Webcam Detection** - Finds the reactor's face and tracks it across the video
2. **Audio Analysis** - Detects silence to create cuts
3. **Smart Zoom** - Zooms into webcam when reactor is speaking
4. **Export** - Renders the final edited video

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                         FRONTEND (React/TS)                      │
├─────────────────────────────────────────────────────────────────┤
│  EditorView.tsx         - Main page layout                       │
│  VideoPreview.tsx       - Video player + webcam overlay          │
│  FaceSelectionModal.tsx - Face picker modal                      │
│  SceneList.tsx          - Detected scenes display                │
│  TrackSelector.tsx      - Audio track dropdown                   │
│  EditSettings.tsx       - Silence threshold, zoom settings       │
│  ActionButtons.tsx      - Analyze / Preview / Export buttons     │
│  AnalysisStats.tsx      - Cut statistics display                 │
│  ExportProgressModal.tsx- Export progress dialog                 │
│  Timeline.tsx           - Visual timeline with cuts              │
├─────────────────────────────────────────────────────────────────┤
│  editorStore.ts         - Zustand state management               │
│  types/editor.ts        - TypeScript type definitions            │
├─────────────────────────────────────────────────────────────────┤
│                         RUST BRIDGE (Tauri)                      │
├─────────────────────────────────────────────────────────────────┤
│  lib.rs                 - Tauri commands calling Python          │
│    editor_load_video    → python editor_api.py load_video        │
│    editor_get_first_frame → python editor_api.py get_first_frame │
│    editor_select_face   → python editor_api.py select_face       │
│    editor_analyze       → python editor_api.py analyze           │
│    editor_preview_frame → python editor_api.py preview_frame     │
│    editor_export        → python editor_api.py export            │
├─────────────────────────────────────────────────────────────────┤
│                         PYTHON BACKEND                           │
├─────────────────────────────────────────────────────────────────┤
│  editor_api.py          - All video processing logic             │
│  core/video/loader.py   - Video loading utilities                │
│  face_recognition lib   - Face encoding for identity matching    │
└─────────────────────────────────────────────────────────────────┘
```

---

## File Locations

| File | Path | Purpose |
|------|------|---------|
| **EditorView.tsx** | `lre-app/src/views/EditorView.tsx` | Main editor page layout |
| **VideoPreview.tsx** | `lre-app/src/components/Editor/VideoPreview.tsx` | Video player with HTML5 video |
| **editorStore.ts** | `lre-app/src/stores/editorStore.ts` | All editor state + actions |
| **editor.ts** | `lre-app/src/types/editor.ts` | TypeScript interfaces |
| **lib.rs** | `lre-app/src-tauri/src/lib.rs` | Rust→Python bridge commands |
| **editor_api.py** | `editor_api.py` (project root) | Python video processing |
| **App.css** | `lre-app/src/App.css` | All styles |

---

## User Workflow

### Step 1: Load Video
```
User clicks "Select Video File"
    ↓
EditorView.handleSelectVideo() → open() dialog
    ↓
editorStore.loadVideo(path)
    ↓
invoke('editor_load_video') → Python load_video()
    → Returns: duration, fps, width, height, audio_tracks
    ↓
invoke('editor_get_first_frame') → Python get_first_frame()
    → Returns: image_base64, faces[] with encodings
    ↓
Shows FaceSelectionModal if faces detected
```

### Step 2: Select Face (Webcam Tracking)
```
User clicks on their face in modal
    ↓
editorStore.selectFace(faceId)
    ↓
invoke('editor_select_face', { videoPath, faceId })
    ↓
Python select_face():
    1. Stores reactor's face ENCODING (128-dim vector)
    2. Samples 60 frames across video
    3. For each frame: finds reactor using encoding match
    4. Groups detections into scenes by position/visibility
    ↓
Returns: scenes[] with { start_time, end_time, region, position, visible }
    ↓
SceneList.tsx displays detected scenes
```

### Step 3: Confirm Scenes + Select Audio Tracks
```
User reviews scenes in SceneList
User clicks "Looks Good"
    ↓
editorStore.confirmScenes() → sets scenesConfirmed = true
    ↓
TrackSelector allows selecting mic/desktop audio tracks
```

### Step 4: Analyze (Find Cuts)
```
User clicks "Analyze" button (ActionButtons.tsx)
    ↓
editorStore.analyze()
    ↓
invoke('editor_analyze', { videoPath, micTrack, desktopTrack, silenceThreshold, minSegmentLength })
    ↓
Python analyze():
    1. Extracts audio from mic track
    2. Detects silence regions
    3. Creates cuts (keep/remove segments)
    4. Calculates zoom levels per segment
    ↓
Returns: cuts[], segments[], stats
    ↓
AnalysisStats.tsx shows results
Timeline.tsx visualizes cuts
```

### Step 5: Preview
```
User clicks "Preview" button
    ↓
VideoPreview plays video with HTML5 <video> element
Webcam overlay updates in real-time based on current scene
```

### Step 6: Export
```
User clicks "Export" button
    ↓
save() dialog → user picks output path
    ↓
editorStore.startExport(outputPath)
    ↓
invoke('editor_export', { videoPath, outputPath, segments, webcamRegion, maxZoom })
    ↓
Python export_video():
    1. Builds FFmpeg filter complex
    2. Applies cuts and zooms
    3. Renders to output file
    ↓
ExportProgressModal shows progress
```

---

## Key Data Structures

### Scene (webcam position at a time range)
```typescript
interface Scene {
  id?: number;
  start_time: number;        // seconds
  end_time: number;          // seconds
  region: { x, y, w, h } | null;  // null if webcam not visible
  position: string;          // "bottom-right", "center", "not-visible"
  visible: boolean;          // true = webcam on screen
  has_webcam: boolean;       // alias for visible
}
```

### Segment (a piece of video to keep with zoom level)
```typescript
interface Segment {
  id: number;
  start: number;   // seconds
  end: number;     // seconds
  scale: number;   // 1.0 = no zoom, 2.0 = 2x zoom
  focus_x: number; // 0-1, zoom center X
  focus_y: number; // 0-1, zoom center Y
}
```

### Cut (silence detection result)
```typescript
interface Cut {
  id: number;
  start: number;
  end: number;
  keep: boolean;  // true = keep, false = cut out
}
```

---

## Python Backend Commands

### `load_video`
```python
def load_video(video_path: str) -> Dict:
    # Returns: success, duration, fps, width, height, audio_tracks[]
```

### `get_first_frame`
```python
def get_first_frame(video_path: str) -> Dict:
    # Extracts first frame, detects faces with encodings
    # Returns: success, image_base64, faces[] with id, x, y, w, h, thumbnail_base64, encoding
```

### `select_face`
```python
def select_face(video_path: str, face_id: int, sample_count: int = 60) -> Dict:
    # KEY FUNCTION: Uses face ENCODING to track reactor
    # Samples frames, matches encoding, groups into scenes
    # Returns: success, scenes[], detection_rate
```

### `analyze`
```python
def analyze(video_path: str, mic_track: int, ...) -> Dict:
    # Detects silence in mic track
    # Returns: success, cuts[], segments[], stats
```

### `export`
```python
def export_video(video_path: str, output_path: str, segments: List, ...) -> Dict:
    # Renders video with FFmpeg
    # Returns: success, output_path, duration
```

---

## Current Issues

### 1. VIDEO PLAYBACK NOT WORKING
**Location:** `VideoPreview.tsx` lines 109-118

**Current Code:**
```typescript
const videoSrc = videoPath ? convertFileSrc(videoPath) : null;
// ...
<video ref={videoRef} src={videoSrc} ... />
```

**Problem:** The `convertFileSrc()` may not be converting Windows paths correctly, or the video format may not be supported by the browser's video element.

**Possible Fixes:**
1. Check if `convertFileSrc` returns a valid URL
2. Add error handling to the video element
3. Check video codec compatibility (H.264 works best)
4. May need to use a custom protocol or streaming

### 2. Button States
**Location:** `ActionButtons.tsx` lines 16-18

```typescript
const canAnalyze = scenesConfirmed && micTrack !== null && desktopTrack !== null;
const canPreview = analysisStatus === 'complete' && cuts.length > 0;
const canExport = canPreview;
```

- **Analyze** requires: scenes confirmed + audio tracks selected
- **Preview** requires: analysis complete + cuts exist
- **Export** requires: same as preview

---

## State Flow Diagram

```
Initial State
    │
    ▼
[Load Video] → videoPath, videoMeta, faces[], firstFrame
    │
    ▼
[Face Modal] → showFaceModal = true
    │
    ▼
[Select Face] → selectedFaceId, scenes[]
    │
    ▼
[Confirm Scenes] → scenesConfirmed = true
    │
    ▼
[Select Tracks] → micTrack, desktopTrack
    │
    ▼
[Analyze] → analysisStatus, cuts[], segments[], stats
    │
    ▼
[Preview] → previewTimestamp, video playback
    │
    ▼
[Export] → exportStatus, outputPath
```

---

## Face Detection System (Key Algorithm)

The face tracking uses **encoding-based matching** (not frame differencing):

```python
# In get_first_frame():
encodings = face_recognition.face_encodings(frame, locations)
# Stores 128-dim vector per face

# In select_face():
_reactor_encoding = selected_face["encoding"]  # Store globally

# In _find_reactor_in_frame():
distances = face_recognition.face_distance(all_encodings, _reactor_encoding)
# Match = distance < 0.7 (tolerance)
# Returns bbox of matched face, or None if not found
```

**Why this works:**
- Encoding is unique to each person's face
- Ignores faces in content being watched
- Works regardless of position on screen
- Handles lighting/angle variations

---

## Dependencies

### Python
- `opencv-python` - Video/image processing
- `face_recognition` - Face detection and encoding (REQUIRED)
- `dlib` (via `dlib-bin`) - Backend for face_recognition
- `numpy` - Array operations

### Rust/Tauri
- `tauri` - Desktop app framework
- `serde_json` - JSON parsing
- `tauri-plugin-dialog` - File dialogs

### Frontend
- `react` - UI framework
- `zustand` - State management
- `@tauri-apps/api` - Tauri communication

---

## Quick Debug Commands

```bash
# Test face detection from CLI
cd c:\Users\Yeyian PC\Desktop\LiveReactionEditor
python editor_api.py get_first_frame --video "path/to/video.mp4"

# Test scene detection
python editor_api.py select_face --video "path/to/video.mp4" --face-id 0

# Check if face_recognition is working
python -c "import face_recognition; print('OK')"

# Run the app
cd lre-app
npm run tauri dev
```

---

## Next Steps to Fix Playback

1. **Debug `convertFileSrc`:**
   ```typescript
   console.log('videoPath:', videoPath);
   console.log('videoSrc:', videoSrc);
   ```

2. **Add video error handling:**
   ```typescript
   <video
     onError={(e) => console.error('Video error:', e)}
     onCanPlay={() => console.log('Video can play')}
   />
   ```

3. **Check if video loads at all:**
   - Open dev tools → Network tab
   - See if video file is being requested

4. **Alternative: Use base64 frames for preview**
   - Fall back to `seekPreview()` which uses Python to extract frames
   - Slower but guaranteed to work

---

## Contact Points in Code

| Feature | Primary File | Key Function |
|---------|--------------|--------------|
| Video loading | `editorStore.ts` | `loadVideo()` |
| Face selection | `editorStore.ts` | `selectFace()` |
| Scene tracking | `editor_api.py` | `select_face()` |
| Audio analysis | `editor_api.py` | `analyze()` |
| Video playback | `VideoPreview.tsx` | `togglePlay()` |
| Export | `editor_api.py` | `export_video()` |
| Rust bridge | `lib.rs` | `editor_*` commands |
