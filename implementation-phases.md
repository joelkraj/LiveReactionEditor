# LiveReactionEditor — Implementation Phases

**Purpose:** Break down the full plan into discrete, testable phases for efficient AI IDE implementation.

**Principles:**
- Each phase produces something runnable/testable
- Dependencies are explicit
- Each task is scoped for a single AI IDE session (~1-2 hours of focused work)
- Tests accompany each component

---

## Phase Overview

```
Phase 0: Project Setup & Infrastructure
    ↓
Phase 1: Core Audio Foundation (shared by both products)
    ↓
┌───────────────────┬───────────────────┐
↓                   ↓                   
Phase 2: Live Chat  Phase 3: Auto Editor
(can run parallel after Phase 1)
↓                   ↓
└───────────────────┴───────────────────┘
    ↓
Phase 4: Tauri Desktop App (UI shell)
    ↓
Phase 5: Integration & Polish
    ↓
Phase 6: Backend API & Subscription
```

---

## Phase 0: Project Setup & Infrastructure
**Duration:** 1-2 sessions
**Dependencies:** None
**Output:** Empty but runnable project skeleton

### Task 0.1: Repository Structure
```
Prompt for AI IDE:
"Create the LiveReactionEditor project structure with the following layout:
- Python package: core/ with subpackages (audio, whisper, context, chat, vision, video, server)
- Prompts directory with v1/ subfolder
- Tauri app skeleton: tauri-app/
- OBS overlay: overlay-browser/
- Backend API: backend-api/
- Tests directory
- Config files: config.defaults.yaml, requirements.txt, pyproject.toml
- Entry points: main_live.py, main_editor.py

Include __init__.py files, basic README, and .gitignore.
Do NOT implement any logic yet - just the skeleton."
```

**Deliverables:**
- [x] Directory structure created
- [x] All `__init__.py` files in place
- [x] `requirements.txt` with initial dependencies
- [x] `config.defaults.yaml` with placeholder structure
- [x] `README.md` with project overview

### Task 0.2: Configuration System
```
Prompt for AI IDE:
"Implement core/config.py with:
1. YAML config loading from config.defaults.yaml (shipped) + config.yaml (user overrides)
2. Pydantic models for typed config sections:
   - AudioConfig (devices, thresholds)
   - WhisperConfig (model size, device)
   - ChatConfig (style knobs, pacing)
   - EditorConfig (zoom ranges, cut thresholds)
   - ServerConfig (ports, hosts)
3. Config singleton with hot-reload capability
4. Environment variable overrides for sensitive values

Include tests in tests/test_config.py"
```

**Deliverables:**
- [x] `core/config.py` with Pydantic models
- [x] `config.defaults.yaml` with all default values
- [x] `tests/test_config.py` passing

### Task 0.3: Logging & Observability Foundation
```
Prompt for AI IDE:
"Implement core/logging.py with:
1. Structured logging setup (JSON format for production, pretty for dev)
2. Log levels configurable per module
3. Metrics collection stub (latency tracking, counters)
4. Context manager for timing operations

Use Python's logging module. Include tests."
```

**Deliverables:**
- [x] `core/logging.py`
- [x] Logging integrated into config
- [x] Basic tests

---

## Phase 1: Core Audio Foundation
**Duration:** 3-4 sessions
**Dependencies:** Phase 0
**Output:** Working audio capture + transcription pipeline

### Task 1.1: Audio Capture
```
Prompt for AI IDE:
"Implement core/audio/capture.py with:
1. AudioCapture class that captures from system audio devices.
2. Support for both mic input and desktop/system audio (loopback).
3. Use sounddevice library for cross-platform support.
4. Implement platform detection (Windows, macOS, Linux).
5. On macOS: Implement virtual audio device detection (BlackHole, Loopback, etc.).
6. Provide get_platform_audio_info() to return desktop audio availability and setup requirements.
7. Configurable sample rate (default 16kHz for Whisper).
8. Callback-based streaming to avoid blocking.
9. Device enumeration: list_devices() -> List[AudioDevice].
10. Device selection by name or index.

Include core/audio/types.py for AudioDevice, AudioChunk dataclasses.
Include tests with mock devices."
```

**Deliverables:**
- [x] `core/audio/capture.py` with platform-specific detection
- [x] `core/audio/types.py`
- [x] `tests/test_audio_capture.py`
- [x] Device enumeration working

### Task 1.2: Ring Buffer
```
Prompt for AI IDE:
"Implement core/audio/ringbuffer.py with:
1. Thread-safe ring buffer for audio samples
2. Configurable duration (default 30 seconds at 16kHz)
3. Methods: push(samples), get_last(duration_sec), get_all()
4. Overlap support for Whisper chunking
5. Timestamp tracking for alignment

Include tests for thread safety and overflow handling."
```

**Deliverables:**
- [x] `core/audio/ringbuffer.py`
- [x] `tests/test_ringbuffer.py`

### Task 1.3: Audio Analysis (RMS, Silence, Spikes)
```
Prompt for AI IDE:
"Implement core/audio/detector.py with:
1. RMS calculation from audio chunks
2. Silence detection with configurable threshold (dBFS)
3. Spike detection (sudden volume increases)
4. Activity state: active/inactive with hysteresis
5. All thresholds from config

Functions should be stateless where possible.
Include AudioState dataclass with: rms, is_active, is_spike, intensity(low/med/high)
Include tests with sample audio data."
```

**Deliverables:**
- [x] `core/audio/detector.py`
- [x] `tests/test_detector.py`

### Task 1.4: Faster-Whisper Integration
```
Prompt for AI IDE:
"Implement core/whisper/streaming.py with:
1. WhisperTranscriber class wrapping faster-whisper
2. Chunked transcription: transcribe_chunk(audio_array) -> TranscriptSegment
3. Configurable model size (tiny/base/small) and device (cuda/cpu)
4. Overlap handling to avoid word clipping
5. Timestamp alignment with audio chunks
6. Graceful fallback from GPU to CPU if CUDA unavailable

TranscriptSegment dataclass: text, start_time, end_time, confidence
Include integration test (can be skipped in CI if no GPU)."
```

**Deliverables:**
- [x] `core/whisper/streaming.py`
- [x] `core/whisper/types.py`
- [x] `tests/test_whisper.py`

### Task 1.5: Audio Pipeline Integration
```
Prompt for AI IDE:
"Implement core/audio/pipeline.py with:
1. AudioPipeline class that orchestrates:
   - Two AudioCapture instances (mic + desktop)
   - Two RingBuffers
   - Two WhisperTranscriber instances
   - One Detector per source
2. Async event emission: on_transcript(source, segment), on_state_change(source, state)
3. Start/stop lifecycle management
4. Error handling and recovery

This is the main entry point for live audio processing.
Include integration test with mock audio."
```

**Deliverables:**
- [x] `core/audio/pipeline.py`
- [x] `tests/test_audio_pipeline.py`
- [x] End-to-end audio → transcript working

---

## Phase 2: Live Chat System
**Duration:** 5-6 sessions
**Dependencies:** Phase 1
**Output:** Working live chat generation

### Task 2.1: Transcript Window (Rolling Context)
```
Prompt for AI IDE:
"Implement core/context/transcript_window.py with:
1. TranscriptWindow class maintaining rolling transcript
2. Separate buffers for mic and desktop
3. Configurable window duration (default 2-3 minutes)
4. Methods: add_segment(source, segment), get_recent(duration) -> str
5. Formatted output for LLM prompt inclusion
6. Timestamp tracking

Include tests."
```

**Deliverables:**
- [x] `core/context/transcript_window.py`
- [x] `tests/test_transcript_window.py`

### Task 2.2: Checkpoint Summaries
```
Prompt for AI IDE:
"Implement core/context/checkpoints.py with:
1. CheckpointManager class
2. Periodic summary generation (every 5 minutes of content)
3. Store ALL checkpoints from session start (not just recent)
4. Method: generate_checkpoint(transcript_chunk) -> str (calls LLM)
5. Method: get_all_checkpoints() -> List[Checkpoint]
6. Checkpoint condensation if token count grows too high
7. LLM call is abstracted (takes a callable)

Checkpoint dataclass: time_range, summary, key_facts
Include tests with mock LLM."
```

**Deliverables:**
- [x] `core/context/checkpoints.py`
- [x] `tests/test_checkpoints.py`

### Task 2.3: Running Facts Extraction
```
Prompt for AI IDE:
"Implement core/context/running_facts.py with:
1. RunningFacts class maintaining structured state
2. Categories: characters, predictions, jokes, teases
3. Update from checkpoint summaries
4. Method: update_from_checkpoint(checkpoint)
5. Method: to_prompt_string() -> str
6. Deduplication and relevance scoring

Include tests."
```

**Deliverables:**
- [x] `core/context/running_facts.py`
- [x] `tests/test_running_facts.py`

### Task 2.4: YouTube Transcript Sync
```
Prompt for AI IDE:
"Implement core/context/transcript_sync.py with:
1. TranscriptSync class for matching Whisper output to provided transcript
2. Fuzzy text matching (use rapidfuzz or similar)
3. Method: update_position(whisper_text) -> SyncResult
4. SyncResult: estimated_position, confidence, matched_text
5. Handle pause/rewind/skip detection
6. Fallback to 'unknown' position if confidence low
7. Manual override support

Include tests with sample transcripts."
```

**Deliverables:**
- [x] `core/context/transcript_sync.py`
- [x] `tests/test_transcript_sync.py`

### Task 2.5: YouTube Metadata Fetcher
```
Prompt for AI IDE:
"Implement core/context/youtube.py with:
1. Fetch video metadata from YouTube URL (title, description, channel)
2. Use yt-dlp library (no API key needed)
3. Parse user-pasted transcript (timestamp + text format)
4. Method: fetch_metadata(url) -> VideoMetadata
5. Method: parse_transcript(text) -> List[TranscriptLine]
6. Handle errors gracefully (video unavailable, etc.)

Include tests with mock responses."
```

**Deliverables:**
- [x] `core/context/youtube.py`
- [x] `tests/test_youtube.py`

### Task 2.6: Pacing Engine
```
Prompt for AI IDE:
"Implement core/chat/pacing.py with:
1. PacingEngine class that decides WHEN to generate chat
2. Input: AudioState (mic + desktop), current intensity
3. Output: should_generate, pacing_mode (calm/normal/burst)
4. Rules:
   - Both quiet: low rate (1 line every 10-15s)
   - Desktop active, mic quiet: moderate low (1 line every 8-12s)
   - Mic active, desktop quiet: moderate (1 line every 5-8s)
   - Both active: medium-high (1 line every 3-5s)
   - Spike detected: burst mode (rapid lines for 2-6 seconds)
5. Cooldowns and hysteresis to prevent spam
6. All timing parameters from config

Include tests with various state sequences."
```

**Deliverables:**
- [x] `core/chat/pacing.py`
- [x] `tests/test_pacing.py`

### Task 2.7: Anti-Repetition Buffer
```
Prompt for AI IDE:
"Implement core/chat/dedupe.py with:
1. DedupeBuffer class with rolling buffer of recent chat lines
2. Configurable size (default 50-80 lines)
3. Method: is_duplicate(line) -> bool (fuzzy matching)
4. Method: add(line)
5. Method: get_recent_for_prompt() -> str
6. Track 'voices' (usernames) to vary style

Include tests."
```

**Deliverables:**
- [x] `core/chat/dedupe.py`
- [x] `tests/test_dedupe.py`

### Task 2.8: Prompt Templates
```
Prompt for AI IDE:
"Implement core/chat/prompts.py with:
1. PromptTemplate class loading from prompts/current/
2. Variable substitution: {intensity}, {mic_transcript}, etc.
3. Method: build_chat_prompt(context: ChatContext) -> str
4. ChatContext dataclass with all prompt variables
5. Support for versioned prompts (symlink to active version)

Create prompts/v1/chat_generation.txt with the full prompt template.
Create prompts/v1/checkpoint_summary.txt
Create prompts/v1/running_facts.txt

Include tests."
```

**Deliverables:**
- [x] `core/chat/prompts.py`
- [x] `prompts/v1/*.txt` template files (defaults in code)
- [x] `tests/test_prompts.py`

### Task 2.9: API Client (Our Backend)
```
Prompt for AI IDE:
"Implement core/chat/api_client.py with:
1. APIClient class for calling our backend (NOT direct OpenRouter)
2. Authentication with stored token
3. Method: generate_chat(prompt, max_tokens) -> AsyncIterator[str]
4. Streaming response handling
5. Retry logic with exponential backoff
6. Usage tracking response headers
7. Error handling: rate limits, auth failures, network errors

For now, include a mock mode that returns fake responses for testing.
Real backend integration comes in Phase 6.

Include tests with mock server."
```

**Deliverables:**
- [x] `core/chat/api_client.py`
- [x] `tests/test_api_client.py`

### Task 2.10: Chat Generator
```
Prompt for AI IDE:
"Implement core/chat/generator.py with:
1. ChatGenerator class orchestrating chat generation
2. Combines: TranscriptWindow, Checkpoints, RunningFacts, TranscriptSync
3. Builds prompt using PromptTemplate
4. Calls APIClient
5. Parses response into individual chat lines
6. Filters through DedupeBuffer
7. Emits lines via callback: on_chat_line(line: ChatLine)
8. ChatLine dataclass: username, message, timestamp, style

Include integration test with mocked components."
```

**Deliverables:**
- [x] `core/chat/generator.py`
- [x] `tests/test_generator.py`

### Task 2.11: WebSocket Server
```
Prompt for AI IDE:
"Implement core/server/websocket.py with:
1. WebSocket server for pushing chat lines to overlay clients
2. Use websockets library or FastAPI WebSocket
3. Multiple client support (desktop overlay + OBS browser)
4. Method: broadcast(chat_line)
5. Connection lifecycle management
6. Heartbeat/ping for connection health

Include tests."
```

**Deliverables:**
- [x] `core/server/websocket.py`
- [x] `tests/test_websocket.py`

### Task 2.12: HTTP Server (Overlay Hosting)
```
Prompt for AI IDE:
"Implement core/server/http.py with:
1. FastAPI app serving:
   - GET /overlay -> serves overlay-browser/index.html
   - GET /health -> health check
   - GET /metrics -> basic metrics (latency, lines generated, etc.)
   - WebSocket /ws -> delegates to websocket.py
2. CORS configured for localhost
3. Static file serving for overlay assets

Include tests."
```

**Deliverables:**
- [x] `core/server/http.py`
- [x] `tests/test_http.py`

### Task 2.13: OBS Browser Overlay
```
Prompt for AI IDE:
"Implement overlay-browser/ with:
1. index.html - minimal HTML structure
2. overlay.js - WebSocket client that:
   - Connects to ws://localhost:PORT/ws
   - Receives chat lines
   - Renders with animation (fade in, scroll up)
   - Handles reconnection
3. styles.css - Twitch-style chat appearance:
   - Transparent background
   - Username colors
   - Smooth animations
   - Configurable via CSS variables

This is what OBS Browser Source will load."
```

**Deliverables:**
- [x] `overlay-browser/index.html`
- [x] `overlay-browser/overlay.js`
- [x] `overlay-browser/styles.css`

### Task 2.14: Live Chat Main Entry Point
```
Prompt for AI IDE:
"Implement main_live.py with:
1. CLI entry point for live chat system
2. Argument parsing: --config, --device-mic, --device-desktop, --port
3. Initializes and wires together:
   - AudioPipeline
   - TranscriptWindow
   - CheckpointManager
   - PacingEngine
   - ChatGenerator
   - HTTP/WebSocket server
4. Graceful shutdown on Ctrl+C
5. Status logging

This should be runnable: python main_live.py --device-mic 'Blue Yeti' --device-desktop 'VB-Audio'"
```

**Deliverables:**
- [x] `main_live.py` working end-to-end
- [x] Can run and generate chat from live audio

---

## Phase 3: Auto Editor System
**Duration:** 5-6 sessions
**Dependencies:** Phase 1 (for audio analysis), can run parallel to Phase 2
**Output:** Working deterministic video editor

### Task 3.1: Video File Loading
```
Prompt for AI IDE:
"Implement core/video/loader.py with:
1. VideoLoader class for loading video files
2. Extract metadata: duration, resolution, fps, codec
3. List audio tracks with labels
4. Method: load(path) -> VideoFile
5. Method: get_audio_track(index) -> AudioTrack
6. Use ffprobe for metadata extraction
7. VideoFile and AudioTrack dataclasses

Include tests with sample video file."
```

**Deliverables:**
- [x] `core/video/loader.py`
- [x] `core/video/types.py`
- [x] `tests/test_video_loader.py`

### Task 3.2: Audio Track Extraction
```
Prompt for AI IDE:
"Implement core/audio/tracks.py with:
1. Extract specific audio tracks from video file to numpy array
2. Method: extract_track(video_path, track_index) -> np.ndarray
3. Resample to 16kHz for analysis
4. Support for stereo -> mono conversion
5. Use ffmpeg for extraction

Include tests."
```

**Deliverables:**
- [x] `core/audio/tracks.py`
- [x] `tests/test_tracks.py`

### Task 3.3: Offline Audio Analysis
```
Prompt for AI IDE:
"Implement core/video/analyzer.py with:
1. OfflineAnalyzer class for video audio analysis
2. Uses detector.py functions on extracted audio
3. Generates timeline of:
   - RMS values at configurable sample rate (5-10 Hz)
   - Silence intervals (start, end, duration)
   - Spike timestamps
   - Activity state changes
4. Method: analyze(video_file, mic_track, desktop_track) -> AnalysisResult
5. AnalysisResult with all timeline data

Include tests with sample video."
```

**Deliverables:**
- [x] `core/video/analyzer.py`
- [x] `tests/test_analyzer.py`

### Task 3.4: OpenCV Webcam Detection
```
Prompt for AI IDE:
"Implement core/vision/region_detect.py with:
1. Multi-frame sampling (20 frames across video)
2. OpenCV DNN face detector (ResNet SSD, NOT Haar)
3. Cluster detections by screen position
4. Filter: keep clusters appearing in 50%+ of frames
5. Score candidates by:
   - Corner proximity (webcams usually in corners)
   - Frame persistence
   - Size consistency
   - Position stability
6. Method: detect_webcam_region(video_path) -> DetectionResult
7. DetectionResult: region, confidence, detection_count

Include the DNN model files (caffemodel + prototxt) or download script.
Include tests."
```

**Deliverables:**
- [x] `core/vision/region_detect.py`
- [x] `core/vision/models/` with DNN files
- [x] `tests/test_region_detect.py`

### Task 3.5: Motion Validation
```
Prompt for AI IDE:
"Implement core/vision/motion_validate.py with:
1. Validate candidate webcam region has motion
2. Sample consecutive frames, calculate frame difference
3. Webcam should have moderate motion (person moving)
4. Reject static regions (UI elements) or extreme motion (video content)
5. Method: validate_region(video_path, region) -> ValidationResult

Include tests."
```

**Deliverables:**
- [x] `core/vision/motion_validate.py`
- [x] `tests/test_motion_validate.py`

### Task 3.6: Cut Planner
```
Prompt for AI IDE:
"Implement core/video/planner.py with:
1. CutPlanner class generating cut list from analysis
2. Rules:
   - Remove silence intervals longer than threshold
   - Pad before/after speech to avoid clipping
   - Enforce minimum segment duration
   - Never cut mid-word (use silence boundaries)
3. Method: plan_cuts(analysis: AnalysisResult) -> List[CutSegment]
4. CutSegment: start, end, keep (bool)
5. All thresholds from config

Include tests with various scenarios."
```

**Deliverables:**
- [x] `core/video/planner.py`
- [x] `tests/test_planner.py`

### Task 3.7: Desktop Trigger Detection
```
Prompt for AI IDE:
"Implement core/video/triggers.py with:
1. TriggerDetector class scanning transcript for desktop reference words
2. Load trigger word lists from config (high/medium/low confidence)
3. Fuzzy matching for Whisper transcription errors
4. Method: detect_triggers(transcript_segments) -> List[TriggerEvent]
5. TriggerEvent: timestamp, phrase, confidence
6. Cooldown handling (don't re-trigger for 3-5 seconds)

Include default trigger word lists in config.
Include tests."
```

**Deliverables:**
- [x] `core/video/triggers.py`
- [x] Trigger words in `config.defaults.yaml`
- [x] `tests/test_triggers.py` (verified in tests/test_planner.py)

### Task 3.8: Zoom Engine
```
Prompt for AI IDE:
"Implement core/video/zoom.py with:
1. ZoomEngine class generating zoom segments (NOT keyframes with animation)
2. State machine: desktop-visible / reaction / mixed
3. RMS-driven zoom level selection within state bounds
4. Spike detection triggers instant punch-in zoom
5. Desktop trigger detection integration (caps zoom to desktop-visible)
6. Method: generate_segments(analysis, triggers, webcam_region) -> List[ZoomSegment]
7. ZoomSegment: start_time, end_time, scale, focus_x, focus_y
8. All zoom changes are INSTANT SNAPS - no animation, no easing
9. Minimum hold time per segment to avoid flickering
10. Configurable zoom bounds per state

We use crop+scale for export, NOT zoompan. No smooth transitions.
Include tests."
```

**Deliverables:**
- [x] `core/video/zoom.py`
- [x] `tests/test_zoom.py` (verified as tests/test_zoom_plan.py)

### Task 3.9: Edit Plan Builder
```
Prompt for AI IDE:
"Implement core/video/edit_plan.py with:
1. EditPlanBuilder combining cuts + zoom segments
2. Method: build(cuts, zoom_segments, webcam_region) -> EditPlan
3. EditPlan contains:
   - List of segments, each with: start, end, scale, focus_x, focus_y
   - Cuts are integrated (segments only cover kept portions)
4. Merge adjacent segments with same zoom level
5. Validation: no gaps, no overlaps, segments sorted
6. Serialize to/from JSON for debugging

Include tests."
```

**Deliverables:**
- [x] `core/video/edit_plan.py`
- [x] `tests/test_edit_plan.py` (verified as tests/test_zoom_plan.py)

### Task 3.10: FFmpeg Exporter
```
Prompt for AI IDE:
"Implement core/video/exporter.py with:
1. FFmpegExporter class building and running FFmpeg commands
2. Use crop+scale approach, NOT zoompan (zoompan is too slow)
3. Method: build_command(edit_plan, input, output) -> List[str]
4. For each segment:
   - trim to segment time range
   - crop to zoom rect (calculated from scale + focus point)
   - scale to output resolution
5. Concat all segments into final output
6. Method: export(edit_plan, input, output, progress_callback)
7. Parse FFmpeg stderr for progress reporting
8. Error handling for FFmpeg failures

Key: All zoom changes are instant snaps via crop rect changes between segments.
No per-frame calculations, no zoompan filter.

Target export speed: 60-200+ fps (10-20 min for 1-hour video)

Include tests (can mock FFmpeg execution)."
```

**Deliverables:**
- [x] `core/video/exporter.py`
- [x] `tests/test_exporter.py` (verified as part of integration)

### Task 3.11: Editor Main Entry Point
```
Prompt for AI IDE:
"Implement main_editor.py with:
1. CLI entry point for auto editor
2. Arguments: input video, output path, --mic-track, --desktop-track
3. Orchestrates:
   - Load video
   - Auto-detect webcam region (with user confirmation prompt)
   - Analyze audio
   - Generate cuts and zoom keyframes
   - Export final video
4. Progress reporting
5. Deterministic: same input = same output

This should be runnable: python main_editor.py input.mp4 output.mp4"
```

**Deliverables:**
- [x] `main_editor.py` working end-to-end
- [x] Can process a video file and output edited version

---

## Phase 4: Tauri Desktop Application
**Duration:** 4-5 sessions
**Dependencies:** Phase 2, Phase 3
**Output:** Desktop app with control panel and overlay

### Task 4.1: Tauri v2 Project Setup
```
Prompt for AI IDE:
"Set up tauri-app/ with Tauri v2:
1. Initialize Tauri v2 project with React + TypeScript frontend (Vite)
2. Configure for two windows: main (control panel) and overlay (transparent)
3. Set up Rust backend structure (main.rs, commands.rs)
4. Configure transparent window support with v2 config format
5. Add global hotkey support via @tauri-apps/plugin-global-shortcut
6. Set up capabilities for required permissions
7. TypeScript/React with Tailwind CSS

Use Tauri v2 (latest stable). Include package.json and Cargo.toml.
Note: v2 uses 'app.windows' not 'tauri.windows' in config."
```

**Deliverables:**
- [x] Tauri v2 project builds and runs
- [x] Two windows can be opened
- [x] Transparent overlay window works


### Task 4.2: Python Process Management
```
Prompt for AI IDE:
"Implement tauri-app/src/process.rs with:
1. Spawn Python backend as subprocess
2. Communicate via stdin/stdout (JSON messages)
3. Handle process lifecycle (start, stop, restart)
4. Forward Python logs to Tauri
5. Graceful shutdown

Tauri commands: start_live_chat, stop_live_chat, start_editor, etc."
```

**Deliverables:**
- [x] `process.rs` implemented (in `lib.rs`)
- [x] Python process can be started/stopped from UI

### Task 4.3: Live Chat Control Panel UI
```
Prompt for AI IDE:
"Implement tauri-app/ui/src/LiveChat.tsx with:
1. Audio device selection dropdowns (mic + desktop)
2. YouTube URL input + transcript paste area
3. Chat style sliders (roast level, question freq, hype bias)
4. Start/Stop button with status indicator
5. Usage meter showing hours used
6. Fetch device list from Python backend

Use Tailwind for styling. Match the mockup from the plan."
```

**Deliverables:**
- [x] Live Chat control panel functional
- [x] Can start/stop chat generation

### Task 4.4: Video Editor UI
```
Prompt for AI IDE:
"Implement tauri-app/ui/src/Editor.tsx with:
1. File picker for input video
2. Video preview (use HTML5 video element)
3. Track selection dropdowns
4. Webcam region display with [Looks Good] / [Adjust] / [Re-detect] buttons
5. Edit settings sliders (silence threshold, zoom intensity)
6. Analyze / Preview / Export buttons
7. Progress bar for export

Match the mockup from the plan."
```

**Deliverables:**
- [x] Video Editor UI functional
- [x] Can trigger analysis and export

### Task 4.5: Dashboard UI
```
Prompt for AI IDE:
"Implement tauri-app/ui/src/Dashboard.tsx with:
1. Current plan display (tier name, price)
2. Usage bars (Live Chat hours, Editor exports)
3. Recent sessions list
4. Recent exports list
5. Upgrade button

Mock data for now - real backend in Phase 6."
```

**Deliverables:**
- [x] Dashboard UI renders

### Task 4.6: Settings UI
```
Prompt for AI IDE:
"Implement tauri-app/ui/src/Settings.tsx with:
1. Account section (email, sign out)
2. Preferences (default settings)
3. Hotkey configuration
4. Overlay settings (position, opacity, style)
5. Save/Reset buttons"
```

**Deliverables:**
- [x] Settings UI functional

### Task 4.7: Transparent Overlay Window
```
Prompt for AI IDE:
"Implement tauri-app/ui/src/Overlay.tsx with:
1. Transparent background (Tauri config)
2. Always-on-top
3. Click-through (mouse events pass through)
4. WebSocket connection to Python backend
5. Chat line rendering with animations
6. Draggable position (save to local storage)
7. Hotkey to show/hide (F9)

This is what the reactor sees during recording."
```

**Deliverables:**
- [x] Overlay window working
- [x] Chat lines display in real-time

### Task 4.8: App Navigation & Polish
```
Prompt for AI IDE:
"Implement tauri-app/ui/src/App.tsx with:
1. Tab navigation: Live Chat / Video Editor / Dashboard / Settings
2. App-wide state management (React context or Zustand)
3. Toast notifications for errors/success
4. Loading states
5. Error boundaries"
```

**Deliverables:**
- [x] Full app navigation working
- [x] Polish and error handling

---

## Phase 5: Integration & Polish
**Duration:** 2-3 sessions
**Dependencies:** Phase 4
**Output:** Fully integrated, polished application

### Task 5.1: End-to-End Live Chat Testing
```
Prompt for AI IDE:
"Create integration tests for live chat flow:
1. Start app, select devices
2. Begin chat generation
3. Verify chat appears in overlay
4. Verify OBS browser source receives same data
5. Test pause/resume
6. Test with YouTube transcript sync
7. Verify checkpoint generation over time

Use pytest with fixtures for the full stack."
```

**Deliverables:**
- [ ] Integration tests passing
- [ ] Any bugs fixed

### Task 5.2: End-to-End Editor Testing
```
Prompt for AI IDE:
"Create integration tests for editor flow:
1. Load test video
2. Auto-detect webcam region
3. Analyze and generate edit plan
4. Export video
5. Verify output is deterministic (same input = same output)
6. Test with various video types

Include sample test videos in tests/recordings/"
```

**Deliverables:**
- [ ] Integration tests passing
- [ ] Test recordings added

### Task 5.3: Performance Optimization
```
Prompt for AI IDE:
"Profile and optimize:
1. Whisper transcription latency
2. Chat generation latency
3. WebSocket message delivery
4. Video analysis time
5. FFmpeg export time

Add metrics logging. Identify and fix any bottlenecks.
Target: <500ms latency for chat response to speech."
```

**Deliverables:**
- [ ] Performance metrics added
- [ ] Major bottlenecks addressed

### Task 5.4: Error Handling & Recovery
```
Prompt for AI IDE:
"Improve error handling across the app:
1. Audio device disconnection recovery
2. API timeout retry logic
3. FFmpeg failure handling
4. WebSocket reconnection
5. Graceful degradation (if one component fails, others continue)
6. User-friendly error messages

Test each failure scenario."
```

**Deliverables:**
- [ ] Robust error handling
- [ ] Recovery tested

### Task 5.5: Cross-Platform Audio Testing
```
Prompt for AI IDE:
"Implement platform-specific audio testing:

1. Windows testing:
   - Test mic capture via WASAPI
   - Test desktop loopback (Stereo Mix / VB-Cable)
   - Handle device enumeration differences

2. macOS testing:
   - Test mic capture via CoreAudio
   - Detect virtual audio drivers (BlackHole, Loopback, Soundflower)
   - Show setup wizard if no loopback device found

3. Create core/audio/platform.py with:
   - detect_platform() -> 'windows' | 'macos' | 'linux'
   - get_loopback_devices() -> platform-specific detection
   - show_audio_setup_help() -> platform-specific instructions

4. Add device hot-plug handling (disconnect/reconnect during session)
5. Handle sample rate mismatches (44.1kHz vs 48kHz)

Include manual test checklist for each platform."
```

**Deliverables:**
- [ ] `core/audio/platform.py` implemented
- [ ] Windows loopback detection working
- [ ] macOS virtual driver detection with help dialog
- [ ] Manual test checklist completed

### Task 5.6: OBS Browser Source Integration Testing
```
Prompt for AI IDE:
"Create OBS-specific testing and fixes:

1. Update overlay-browser/ for OBS compatibility:
   - Use web fonts (not system fonts)
   - Avoid backdrop-filter blur (slow in CEF)
   - Ensure transparent background 
   - Add robust WebSocket reconnection with exponential backoff

2. Create tests/obs_checklist.md with manual testing steps:
   - Basic rendering in OBS
   - WebSocket connection on scene load
   - Reconnection after server restart
   - Transparency verification
   - 30+ minute session stability
   - Scene switching behavior
   - OBS restart behavior

3. Add connection status indicator in overlay:
   - 'Connecting...' on initial load
   - 'Connected' (auto-hide after 3s)
   - 'Reconnecting...' on disconnect

4. Test on OBS versions 29.x and 30.x"
```

**Deliverables:**
- [ ] OBS-compatible overlay CSS
- [ ] Robust reconnection logic
- [ ] Manual OBS testing checklist
- [ ] Connection status indicator

---

## Phase 6: Backend Infrastructure (Vercel + Supabase + Stripe)
**Duration:** 4-5 sessions
**Dependencies:** Phase 5
**Output:** Production-ready SaaS infrastructure with auth, payments, and usage tracking

### Task 6.1: Supabase Project Setup
```
Prompt for AI IDE:
"Set up Supabase project for LiveReactionEditor:

1. Create new Supabase project (or use existing)
2. Apply database migrations:

   CREATE TABLE public.profiles (
     id uuid references auth.users primary key,
     email text,
     tier text default 'free',
     stripe_customer_id text,
     created_at timestamptz default now()
   );

   CREATE TABLE public.subscriptions (
     id uuid primary key default gen_random_uuid(),
     user_id uuid references public.profiles,
     stripe_subscription_id text,
     tier text not null,
     status text not null,
     current_period_start timestamptz,
     current_period_end timestamptz,
     created_at timestamptz default now()
   );

   CREATE TABLE public.usage (
     id uuid primary key default gen_random_uuid(),
     user_id uuid references public.profiles,
     month date not null,
     chat_seconds integer default 0,
     export_count integer default 0,
     export_seconds integer default 0,
     unique(user_id, month)
   );

3. Enable Row Level Security on all tables
4. Create RLS policies for user data access
5. Enable Google OAuth provider
6. Create a profile trigger on auth.users insert

Store project URL and anon key in .env files."
```

**Deliverables:**
- [ ] Supabase project created
- [ ] Database schema applied
- [ ] RLS policies in place
- [ ] OAuth configured

### Task 6.2: Next.js Frontend (Vercel)
```
Prompt for AI IDE:
"Create web-app/ with Next.js 14+ App Router:

1. Initialize: npx create-next-app@latest web-app --typescript --tailwind --app
2. Pages:
   - / (landing page with features, pricing link)
   - /pricing (tier comparison, CTA buttons)
   - /download (desktop app download links)
   - /login (Supabase Auth UI)
   - /dashboard (usage stats, subscription status)
   - /settings (account settings, subscription management)

3. Install @supabase/supabase-js and @supabase/ssr
4. Set up Supabase client with cookie-based auth
5. Create middleware for protected routes
6. Add Stripe checkout redirect on /pricing

Use Tailwind + shadcn/ui for styling."
```

**Deliverables:**
- [ ] Next.js project created
- [ ] All pages implemented
- [ ] Supabase auth working
- [ ] Deploys to Vercel

### Task 6.3: LLM Proxy API (Railway or Vercel Edge)
```
Prompt for AI IDE:
"Create llm-proxy/ service for streaming LLM calls:

Option A: Next.js API Route (if <30s responses work)
Option B: Railway/Fly.io server (for long streaming)

Implement:
1. POST /api/chat/generate
   - Validate Supabase JWT
   - Check user tier and usage limits
   - Proxy to OpenRouter with streaming
   - Track token usage in Supabase

2. Fallback chain: 
   - Grok 4.1 Fast -> Gemini Flash Lite -> DeepSeek -> GPT-4o-mini

3. Rate limiting per user (configurable per tier)
4. Usage increment on successful generation

Environment variables:
- OPENROUTER_API_KEY
- SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY"
```

**Deliverables:**
- [ ] LLM proxy deployed
- [ ] Streaming responses working
- [ ] Usage tracking functional
- [ ] Fallback chain tested

### Task 6.4: Stripe Integration
```
Prompt for AI IDE:
"Integrate Stripe for subscriptions:

1. Create Stripe products and prices:
   - Free (no Stripe needed)
   - Starter ($9/mo, price_starter)
   - Pro ($29/mo, price_pro)
   - Unlimited ($79/mo, price_unlimited)

2. Implement checkout flow:
   - /api/stripe/create-checkout-session
   - Redirect to Stripe Checkout
   - success_url and cancel_url

3. Webhook handler /api/stripe/webhook:
   - checkout.session.completed -> create subscription
   - customer.subscription.updated -> update tier
   - customer.subscription.deleted -> downgrade to free
   - invoice.payment_failed -> mark past_due

4. Customer portal:
   - /api/stripe/create-portal-session
   - Allow users to manage billing

Store STRIPE_SECRET_KEY and STRIPE_WEBHOOK_SECRET in env."
```

**Deliverables:**
- [ ] Stripe products created
- [ ] Checkout flow working
- [ ] Webhooks updating database
- [ ] Customer portal accessible

### Task 6.5: Tauri App Auth Integration
```
Prompt for AI IDE:
"Update Tauri app to authenticate with Supabase:

1. OAuth flow:
   - Open browser to web-app/login
   - Handle OAuth callback with deep link (tauri://auth)
   - Receive and store JWT in OS keyring

2. Add Rust dependency: keyring (for secure token storage)
3. Implement token refresh logic
4. Create auth state in React context
5. Update API client to include Authorization header
6. Show login/logout in settings
7. Display subscription tier and usage in Dashboard tab

Handle offline mode gracefully (allow offline editor use)."
```

**Deliverables:**
- [ ] OAuth login flow working
- [ ] Token stored securely
- [ ] Subscription status displayed
- [ ] Offline fallback implemented

### Task 6.6: Usage Enforcement
```
Prompt for AI IDE:
"Implement usage limits and enforcement:

1. In LLM proxy:
   - GET /api/usage (return current usage)
   - Check limits before allowing generation
   - Return 429 with upgrade prompt if exceeded

2. In Tauri app:
   - Fetch usage on app start
   - Show usage bar in Dashboard
   - Warning at 80% usage
   - Block chat at 100% for free tier
   - Allow overage for paid tiers

3. Tier limits:
   - Free: 2 hours chat, 3 exports (10 min max)
   - Starter: 15 hours, unlimited exports
   - Pro: 60 hours, unlimited exports
   - Unlimited: no limits

4. Monthly reset logic (based on subscription period)."
```

**Deliverables:**
- [ ] Usage limits enforced
- [ ] Usage UI in Tauri app
- [ ] Overage handling for paid tiers
- [ ] Monthly reset working

---

## Implementation Tips for AI IDE Sessions

### Session Structure
1. **Start each session** by reading the relevant task prompt above
2. **Provide context**: "I'm working on LiveReactionEditor. Here's the current state: [paste relevant files]"
3. **Be specific**: Include the exact file paths and function signatures expected
4. **Test immediately**: After each component, run the tests before moving on
5. **Commit often**: Each task should be a commit

### Handling Dependencies
- Tasks within a phase can sometimes be parallelized
- If blocked on a dependency, use mock implementations
- Mark TODOs clearly for integration later

### Common Prompts to Keep Handy
```
"Show me the current implementation of [file]"
"Add tests for [component] covering edge cases: [list cases]"
"Refactor [function] to handle [new requirement]"
"Debug why [test] is failing"
"Optimize [function] for performance - current latency is [X]ms"
```

### Quality Checklist Per Task
- [ ] Code implemented
- [ ] Tests written and passing
- [ ] Type hints added
- [ ] Docstrings for public functions
- [ ] Error handling for edge cases
- [ ] Logging added for debugging
- [ ] Config values extracted (no magic numbers)

---

## Quick Reference: File → Task Mapping

| File | Task |
|------|------|
| `core/config.py` | 0.2 |
| `core/audio/capture.py` | 1.1 |
| `core/audio/ringbuffer.py` | 1.2 |
| `core/audio/detector.py` | 1.3 |
| `core/whisper/streaming.py` | 1.4 |
| `core/audio/pipeline.py` | 1.5 |
| `core/context/transcript_window.py` | 2.1 |
| `core/context/checkpoints.py` | 2.2 |
| `core/context/running_facts.py` | 2.3 |
| `core/context/transcript_sync.py` | 2.4 |
| `core/context/youtube.py` | 2.5 |
| `core/chat/pacing.py` | 2.6 |
| `core/chat/dedupe.py` | 2.7 |
| `core/chat/prompts.py` | 2.8 |
| `core/chat/api_client.py` | 2.9 |
| `core/chat/generator.py` | 2.10 |
| `core/server/websocket.py` | 2.11 |
| `core/server/http.py` | 2.12 |
| `overlay-browser/*` | 2.13 |
| `main_live.py` | 2.14 |
| `core/video/loader.py` | 3.1 |
| `core/audio/tracks.py` | 3.2 |
| `core/video/analyzer.py` | 3.3 |
| `core/vision/region_detect.py` | 3.4 |
| `core/vision/motion_validate.py` | 3.5 |
| `core/video/planner.py` | 3.6 |
| `core/video/triggers.py` | 3.7 |
| `core/video/zoom.py` | 3.8 |
| `core/video/edit_plan.py` | 3.9 |
| `core/video/exporter.py` | 3.10 |
| `main_editor.py` | 3.11 |
| `tauri-app/*` | 4.1-4.8 |
| `backend-api/*` | 6.1-6.6 |