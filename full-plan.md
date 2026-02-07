# LiveReactionEditor — Canonical V1 Plan

**Status:** Locked for Implementation
**Date:** 2026-01-31
**Goal:** Build the V1 base with **two real-time outcomes**:

1. **Live simulated chat** that runs **during recording** inside an **OBS Browser Source** (never generated post).
2. **Deterministic long-form auto-editor** (post-record) that outputs one edited long video using **cuts + zooms only** (no AI calls in the editor).

This plan is explicitly **no-vision, no external transcripts, no memory/viral systems**, and no feature creep.

---

## 0) Immutable Scope Lock

### 0.1 In Scope (Only These)

* **LIVE CHAT (Real-time)**

  * Runs while recording/streaming
  * Embedded in OBS as a Browser Source
  * Uses **OpenRouter API** for LLM generation (unified access to multiple providers)
  * Uses **Whisper transcripts only** (mic + desktop) as input
  * Chat is "engagement bait": reactive, promptable, and designed for the reactor to interact with

* **AUTO EDITOR (Post-record, Long-form only)**

  * Loads a finished file
  * Produces a single edited long-form output
  * **No API calls** used anywhere in editing
  * Edits are **cuts + zooms only**
  * Zooms are plentiful, animated, bouncy, intentional, "human editor" feeling

### 0.2 Out of Scope (Hard Exclusions)

* No vision / frames / OCR
* No automatic YouTube transcript fetching (user must paste manually)
* No shorts, no metadata generation, no thumbnails
* No SFX, memes, overlays (other than the chat overlay itself), transitions, color/effects
* No AI involvement in cut timing or zoom timing
* No "viral scoring systems," sentiment throttling, or persistent cross-session memory

---

## 1) System Shape: Two Products in One Repo (But Decoupled)

These are two separate runtime paths that share only low-level utilities (audio capture, Whisper, config).

### 1.1 Live Chat Runtime (Real-time)

* Runs during recording
* Captures mic + desktop audio
* Transcribes both via Whisper
* Feeds rolling transcript windows to LLM via OpenRouter
* Streams chat lines to overlay clients via WebSocket/HTTP
* OBS Browser Source displays overlay in real time

### 1.2 Editor Runtime (Post-record)

* Loads a local video file
* Detects mic + desktop tracks
* Runs deterministic analysis (silence, RMS, spikes)
* Generates timeline and zoom keyframes deterministically
* Exports final long-form video (cuts + zooms)

**Key separation:**
Chat is never generated after the fact; editing never calls any LLM APIs.

---

## 2) Live Chat System (Real-time, OBS Browser Source)

### 2.1 Core Objective

The live chat must:

* Feel like a real Twitch/YouTube chat
* Be highly reactive to mic speech and emotional spikes
* Create "engagement bait" the reactor can play off of:

  * questions the reactor can answer
  * playful accusations / misunderstandings
  * hype moments that amplify reactions
  * "chat culture" patterns: emotes, spam bursts, inside-joke callbacks (short buffer only)

### 2.2 Inputs

Live chat receives only:

* **Mic Whisper transcript stream** (your commentary)
* **Desktop Whisper transcript stream** (source content audio)
* **Deterministic state flags** computed locally from audio signals:

  * mic_active (bool)
  * desktop_active (bool)
  * mic_rms (float)
  * desktop_rms (float)
  * spike (bool)
  * intensity (low/med/high) computed deterministically
  * current pacing mode (calm/normal/burst)

* **Optional: YouTube transcript with timestamps** (see 2.2.1)
* **Optional: Content type hint** (e.g., "horror movie", "podcast", "gameplay")

**It receives no vision.** No video frames, no OCR, no screen capture.

#### 2.2.1 YouTube/Video Transcript Integration (Optional, High-Value)

When the user is reacting to video content with known dialogue, they can optionally provide:

1. **Timestamped transcript** (pasted into UI) — required for this feature
2. **Video URL** (optional) — system pulls title, description, metadata via YouTube API for additional context
3. **Additional context** (optional) — user-provided notes like "this is a horror movie, main character is Sarah"

**Transcript Format:**
User pastes timestamped transcript (standard YouTube format):
```
0:00 Introduction to the video
0:15 "Hey guys, welcome back to..."
1:32 "So today we're going to talk about..."
```

**Benefits:**
* Chat can reference what's about to happen ("chat he doesn't know...")
* Chat can callback to earlier moments accurately
* Solves the "amnesiac chat" problem for scripted content

#### 2.2.2 Transcript Position Sync (Whisper Matching)

The system automatically tracks playback position by matching desktop Whisper output to the provided transcript.

**How it works:**
1. Every 5-10 seconds, take last 15-20 seconds of desktop Whisper output
2. Fuzzy match against transcript text (sliding window search)
3. Find best match position with confidence score
4. Update "current transcript position" estimate
5. If confidence is low (music, silence, foreign language), hold last known position

**This handles:**
* Pausing — desktop audio stops, position holds
* Rewinding — Whisper picks up earlier dialogue, position jumps back
* Skipping forward — Whisper picks up later dialogue, position jumps forward
* Variable playback speed — Whisper still transcribes, matching still works

**Accuracy target:** ±10 seconds is good enough. Chat context remains useful.

**Manual override:** Hotkey to force resync if matching drifts badly. User can also disable YouTube sync entirely.

**Fallback:** If match confidence stays low for extended period, system falls back to Whisper-only mode with checkpoint summaries.

**Limitations:**
* Only works for content with spoken dialogue
* Music-heavy or non-English content may have poor sync
* User must provide transcript manually (YouTube API unreliable for transcripts)

When transcript is unavailable, system falls back to rolling transcript + checkpoint summaries (see 2.6).

### 2.3 Audio Capture and Transcription (Live)

* Capture mic and desktop audio as separate channels or sources
* Maintain a small rolling audio buffer per source (e.g., last 20–30 seconds)
* **faster-whisper** runs continuously in chunked mode:

  * chunk size small enough to be responsive (e.g., 2–3 seconds)
  * overlap to avoid word clipping
* Output timestamps per chunk so the system can align "what was just said" with chat timing

**Important:** The transcripts do not need to be perfect; they must be:

* timely
* stable enough for context grounding

#### 2.3.1 Transcription: faster-whisper (Locked)

We use `faster-whisper` exclusively. It's a CTranslate2 port of OpenAI's Whisper that uses identical model weights but runs **4-8x faster with ~50% less memory**. Same accuracy, dramatically better performance. There's no reason to use the original OpenAI Whisper implementation for local inference.

| Metric | faster-whisper |
|--------|----------------|
| Speed | 4-8x faster than original |
| Memory | ~50% less VRAM |
| CPU support | Optimized (actually usable) |
| Accuracy | Identical to OpenAI Whisper |
| Streaming | Good chunked/streaming support |

**Recommended configuration:**

```python
from faster_whisper import WhisperModel

# GPU (preferred)
model = WhisperModel("base", device="cuda", compute_type="float16")

# CPU fallback
model = WhisperModel("base", device="cpu", compute_type="int8")
```

**Model size selection:**
- `tiny` — fastest, lowest accuracy, use only if CPU-constrained
- `base` — **recommended** — good speed/accuracy balance for real-time
- `small` — better accuracy, still fast enough on GPU
- `medium`/`large` — overkill for real-time, use only for post-processing if needed
- 
- #### 2.3.2 Desktop Audio Capture: Platform Specifics
- 
- | Platform | Mic Capture | Desktop/System Audio Capture |
|----------|-------------|------------------------------|
| **Windows** | ✅ Easy | ✅ Easy (WASAPI loopback) |
| **macOS** | ✅ Easy | ❌ Blocked by default |
| **Linux** | ✅ Easy | ✅ Easy (PulseAudio monitor) |

**The macOS Problem:**
macOS blocks system audio capture at the OS level. Users need to install a virtual audio driver that creates a "loopback" device. Our app detects this and provides guidance.

**Supported Virtual Audio Drivers (macOS):**
- **BlackHole** (Recommended, Free) — Excellent quality, open source.
- **Loopback by Rogue Amoeba** ($99) — Easiest setup, excellent quality.
- **VB-Cable (Mac)** (Free) — Good stability.
- **OBS Virtual Cable** (Free) — Requires OBS to be running.

**Our Approach:**
- **Windows:** Auto-detect WASAPI loopback device. No user setup required.
- **macOS:** 
  1. Detect platform at startup.
  2. Check for known virtual audio devices (BlackHole, Loopback, etc.).
  3. If missing: Show setup guide modal with instructions and download links.
  4. Provide in-app "Refresh Device List" after installation.

### 2.4 Deterministic Timing & Pacing Engine (Authoritative)

This is what makes chat feel "alive" instead of random.

The system decides **when** to request chat lines based on:

* mic activity
* desktop activity
* mic spikes (reaction bursts)
* quiet stretches
* sustained desktop-only stretches (chat "watches" rather than talks)

#### 2.4.1 Chat Rate Rules (Example)

* **Both quiet:** low rate (ambient reactions)
* **Desktop active, mic quiet:** moderate low rate (viewers reacting to content)
* **Mic active, desktop quiet:** moderate rate (chat reacts to reactor)
* **Mic + desktop active:** medium-high (banter)
* **Spike detected:** burst window (rapid lines for 2–6 seconds)

This prevents:

* spam during quiet moments
* dead chat during hype moments

### 2.5 Chat Generation: Single-Pass, Text-only, Streaming

Chat generation uses a single LLM call (via OpenRouter) with all context included:

**Prompt includes:**
* Current state flags (intensity, pacing mode, mic/desktop activity)
* Rolling transcript window (last 2-3 minutes of mic + desktop)
* Checkpoint summary (key facts from earlier — see 2.6)
* YouTube transcript context if available (recent + upcoming lines)
* Content type hint if provided
* Recent chat buffer (for anti-repetition)
* Style knobs (roast level, question frequency, etc.)

**Prompt requests:**
* 3-6 short chat lines appropriate to current moment
* Mix of: emote reactions, questions, hot takes, chat culture patterns
* Lines should feel like different chatters (varied voice/style)

**Output format:** plain text lines, one per line. No JSON, no structured parsing.

**Streaming requirement:**
* Send each chat line to the overlay as soon as it's produced
* The overlay renders it immediately
* This is how it feels real-time

**Why single-pass (not two-pass):**
* Lower latency (one API call vs two)
* Lower cost (~half the tokens)
* Simpler to debug and iterate
* Two-pass separation can be added later if quality suffers

### 2.6 Context Management: Memory That Lasts the Session

The chat needs to feel like real viewers who've been watching the whole time — not goldfish who forget everything after 30 seconds.

**Goal:** A 30-minute reaction should have chat that remembers minute 5 at minute 25.

#### 2.6.1 Rolling Transcript Window (Short-term)

* Maintain last 2-3 minutes of mic + desktop transcripts
* This is the "what just happened" context
* Included in every generation prompt
* High detail, recent events

#### 2.6.2 Checkpoint Summaries (Medium-term Memory)

Every ~5 minutes, generate a compressed summary:

> "Given the last 5 minutes of transcript, list 3-5 key things chat should remember: characters mentioned, major events, streamer reactions, running jokes, predictions made. Be brief."

**Checkpoint chain:**
* Keep ALL checkpoints from session start (not just last 2-3)
* Condense older checkpoints if token count grows too high
* Chat can reference "when X happened 20 minutes ago"

**Example checkpoint:**
```
[00:00-05:00] Reactor started watching horror movie "The Descent". Main character is Sarah. Reactor predicted the friend will die first. Chat roasted reactor for being scared of the cave entrance.
[05:00-10:00] Group entered cave. Reactor jumped at fake-out scare. Sarah's friend Juno acting suspicious. Reactor thinks Juno is hiding something.
```

#### 2.6.3 Provided Transcript Context (When Available)

When user provides timestamped transcript:
* Include ~30 seconds of upcoming transcript (what's about to happen)
* Include ~60 seconds of recent transcript (aligned via Whisper matching)
* Mark what chat "knows" vs what only the video knows (for dramatic irony)

#### 2.6.4 Running Facts (Structured State)

Maintain a small structured state updated throughout session:
* Characters/people mentioned and key facts about them
* Reactor's stated predictions or opinions
* Running jokes that emerged
* Things chat has teased the reactor about

This is extracted from checkpoints and kept compact.

#### 2.6.5 Anti-Repetition Buffer

* Rolling buffer of last 50-80 chat lines emitted
* Included in prompt to prevent duplicate/similar lines
* Also tracks "voices" — which usernames said what style of comment

### 2.7 "Engagement Bait" Controls (User-Tunable, not AI-tunable)

To make chat useful to the reactor, expose a few knobs:

* **Aggression / Roast level** (0–3)
* **Question frequency** (low/med/high)
* **Hype bias** (low/med/high)
* **Confusion / misinterpretation bias** (low/med/high)
* **Spam burst intensity** (low/med/high)

These knobs shape prompts and selection logic. They are deterministic inputs.

### 2.8 Chat Display: Desktop Overlay + OBS Browser Source

The chat system outputs to **two render targets** from the same WebSocket feed:

#### 2.8.1 Desktop Overlay (Primary — What Reactor Sees)

A transparent, always-on-top window that floats over the reactor's content. This is what the reactor actually looks at while recording — no need to glance at a second monitor or OBS preview.

**Why this matters:**
- Reactor sees chat directly on their content
- Natural eye contact maintained
- No awkward looking away mid-reaction
- Chat feels integrated into the workflow

**Features:**
- **Transparent background** — only chat text visible
- **Always-on-top** — stays above other windows
- **Click-through mode** — doesn't block mouse interaction with content underneath
- **Draggable position** — reactor places it where comfortable (saved between sessions)
- **Adjustable opacity** — 30% to 100%
- **Adjustable scale** — fit different monitor sizes/preferences
- **Hotkey toggle** — show/hide instantly (e.g., F9)
- **Multiple styles** — minimal (just text), Twitch-style (usernames + colors), compact

**Implementation:** Tauri transparent window (see Section 4.11 for UI framework decision)

```
┌─────────────────────────────────────────┐
│                                         │
│     [Video/Game content underneath]     │
│                                         │
│                          ┌────────────┐ │
│                          │ xXchatfanXx│ │
│                          │ LETS GOOO  │ │
│                          │            │ │
│                          │ reactor_fan│ │
│                          │ he doesn't │ │
│                          │ know 💀    │ │
│                          └────────────┘ │
│                          [overlay]      │
└─────────────────────────────────────────┘
```

#### 2.8.2 OBS Browser Source (Secondary — What Viewers See)

Still needed so viewers see the chat in the final recording/stream output.

**Setup:**
- Local URL: `http://localhost:PORT/overlay`
- OBS Browser Source loads this URL
- Transparent background (OBS renders transparency)
- Reactor positions it in their scene layout

**Same feed, different styling (optional):**
- Desktop overlay might be minimal (less distracting to reactor)
- OBS overlay might be fuller styled (better for viewers)
- Configurable independently

#### 2.8.3 Architecture

```
┌─────────────────┐
│  Chat Generator │
└────────┬────────┘
         │ WebSocket
         ▼
┌─────────────────┐
│   Chat Server   │
└────────┬────────┘
         │
    ┌────┴────┐
    ▼         ▼
┌───────┐ ┌──────────────┐
│Desktop│ │OBS Browser   │
│Overlay│ │Source        │
│(Tauri)│ │(localhost)   │
└───────┘ └──────────────┘
    │              │
    ▼              ▼
[Reactor sees] [Viewers see]
```

Both clients connect to the same WebSocket endpoint and receive identical chat lines. Styling/positioning is independent.

---

## 3) Deterministic Auto Editor (Post-record, Long Only)

### 3.1 Objective

Given a recording file, produce a clean long-form edit that feels like a human editor:

* removes dead air
* keeps pacing tight
* zooms frequently and intentionally
* zooms "bounce" with intensity
* zooms respect desktop visibility constraints

### 3.2 Inputs

* local video file
* mic track index
* desktop track index
* webcam region (rectangle)
* optional region keyframes if scene layout changes

### 3.3 Audio Analysis (Offline)

Run deterministic analysis per track:

* ffmpeg silence detect
* RMS sampling at fixed cadence (e.g., 5 Hz or 10 Hz if needed for smoother zoom modulation)
* spike detection (mic peaks)
* speech density metrics (words per second if Whisper is available offline, but NOT required)

Editor must not call any external APIs.

### 3.4 Cut Rules (Deterministic)

Cuts are applied using:

* silence intervals (mic + desktop)
* minimum cut length threshold
* safety padding before/after speech to avoid clipped words
* minimum on-screen duration to avoid strobe cuts

This yields a "keep timeline."

### 3.5 Zoom Engine: "Bouncy, Intentional, Human"

Zooms are not a simple "state changes sometimes." They are a continuous-feeling editorial layer driven by signal.

#### 3.5.1 Zoom States (High-level)

* **Desktop-visible state**

  * when desktop audio is active or important
  * when reactor references desktop content (see trigger detection below)
  * zoom is capped (e.g., ≤1.2x) so content stays readable

* **Reaction state**

  * when mic dominates and desktop is quiet
  * zoom is tighter on webcam region
  * allowed zoom range is higher (bounded)

* **Mixed state**

  * both active
  * subtle push-in

#### 3.5.1.1 Desktop Reference Detection (Trigger Words)

The zoom engine must detect when the reactor is **talking about what's on screen**, even if desktop audio is quiet. This prevents zooming in on the reactor's face while they're explaining/pointing at something viewers need to see.

**Detection method:** Scan recent mic transcript (last 5-10 seconds) for trigger words/phrases. If detected, apply desktop-visible zoom cap.

**Trigger Word Categories:**

**Direct Visual References:**
- "look at", "look at this", "look at that", "looking at"
- "see", "see this", "see that", "you see", "can you see", "did you see"
- "watch", "watch this", "watch that", "watching"
- "notice", "notice how", "notice that", "noticed"
- "check out", "check this out"
- "right here", "right there", "over here", "over there"
- "on screen", "on the screen", "onscreen"
- "this part", "that part", "this scene", "that scene"
- "this moment", "that moment"

**Pointing/Spatial References:**
- "right now", "happening now", "currently"
- "here we go", "here it comes", "here it is"
- "there it is", "there he is", "there she is", "there they are"
- "this guy", "that guy", "this person", "that person"
- "this character", "that character"
- "the background", "in the background"
- "top left", "top right", "bottom left", "bottom right"
- "corner", "in the corner"
- "behind him", "behind her", "behind them"
- "next to", "beside"

**Content Discussion:**
- "he's doing", "she's doing", "they're doing"
- "he's saying", "she's saying", "they're saying"
- "what he said", "what she said", "what they said"
- "his face", "her face", "their face", "the face"
- "his expression", "her expression", "that expression"
- "body language"
- "the text", "the caption", "the subtitle", "subtitles"
- "the title", "the thumbnail"
- "the comment", "the comments", "chat is saying"

**Reaction Phrases:**
- "oh my god look", "omg look", "yo look"
- "wait wait wait", "hold on", "pause"
- "rewind", "go back", "let me see that again"
- "play that again", "run that back"
- "did he just", "did she just", "did they just"
- "is that", "was that", "what is that", "what was that"
- "no way", "bro what" (when combined with visual context)

**Video/Content Meta:**
- "the video", "this video", "that video"
- "the clip", "this clip", "that clip"
- "the movie", "this movie", "the film"
- "the show", "this show", "the episode"
- "the game", "this game"
- "the stream", "their stream"

**Reading Aloud Indicators:**
- "it says", "this says", "that says"
- "according to", "apparently"
- "quote", "unquote"
- "reading", "let me read"

**Instructional/Explanatory:**
- "so basically", "what's happening is"
- "the reason", "because look"
- "you can tell", "you can see"
- "pay attention to", "focus on"
- "important part", "key moment"

**Implementation Notes:**

1. **Case-insensitive matching** — "Look at" = "look at" = "LOOK AT"

2. **Fuzzy matching for speech errors** — Whisper might transcribe "look at" as "look it" or "lookit"

3. **Cooldown after trigger** — Once triggered, maintain desktop-visible state for 3-5 seconds minimum (reactor likely still discussing)

4. **Confidence weighting** — Some phrases are stronger indicators:
   - High confidence: "look at this", "right here", "on screen"
   - Medium confidence: "this guy", "what he said"
   - Low confidence: "right now", "no way" (context-dependent)

5. **Combine with audio signals** — If mic is active + trigger detected + desktop was recently active → definitely desktop-visible state

6. **Configurable list** — Store triggers in config file so users can add/remove based on their speaking patterns

**Config structure:**
```yaml
zoom:
  desktop_triggers:
    high_confidence:
      - "look at"
      - "look at this"
      - "right here"
      - "on screen"
      - "check this out"
      # ... etc
    medium_confidence:
      - "this guy"
      - "what he said"
      - "the video"
      # ... etc
    low_confidence:
      - "right now"
      - "no way"
      # ... etc
  trigger_cooldown_seconds: 4
  trigger_lookback_seconds: 8
```

#### 3.5.2 Zoom Modulation (Instant Snaps, Not Smooth)

**All zoom changes are instant snaps** — no smooth animations. This is intentional:
- Faster exports (crop+scale vs zoompan)
- Standard for reaction content
- Feels punchy and intentional

Zoom level is determined by audio state:

* baseline zoom depends on state (desktop-visible vs reaction vs mixed)
* zoom amplitude varies with mic RMS intensity within state bounds
* spikes trigger instant punch-in, then snap back after cooldown

This produces:

* instant zoom-ins during energetic moments
* stable framing during calm segments
* punch-ins on laughs / yelling / shock (instant snap, not animated)

#### 3.5.3 Zoom Behavior Rules

* **All zoom changes are instant** — no animation, no easing
* Snap between zoom levels like cuts between framings
* Enforce minimum hold times per zoom level (avoid rapid flickering)
* Add hysteresis to avoid bouncing between states
* Cooldown after spike punch-in before returning to base zoom

### 3.6 Video Processing: FFmpeg + OpenCV (Locked)

We use **FFmpeg directly** (via subprocess) for editing, plus **OpenCV** for video analysis and region detection.

#### Why FFmpeg Over Other Options

We evaluated several alternatives:

| Option | Verdict | Why |
|--------|---------|-----|
| **FFmpeg (direct)** | ✅ **Selected** | Fast, lightweight, deterministic, no heavy dependencies |
| **OpenShot API (libopenshot)** | ❌ Rejected | GPL license (viral), heavy C++ dependency, overkill |
| **OpenShot Qt (fork)** | ❌ Rejected | Massive maintenance burden, GPL, fighting their architecture |
| **MoviePy** | ❌ Rejected | Slow, memory-heavy, Python overhead |
| **Montage** | ❌ Rejected | Browser-based, limited features, not production-ready |
| **MLT Framework** | ❌ Rejected | Complex C++ integration, overkill |

FFmpeg handles cuts + zooms perfectly. For our deterministic, no-AI editor, we don't need a full NLE framework.

**FFmpeg advantages:**
- Streaming (low memory for hour-long videos)
- Reproducible (same command = identical output)
- No license complications (LGPL/GPL depending on build, but we're just calling CLI)
- Industry standard, well-documented

#### OpenCV for Region Detection (Hybrid Approach)

**Important:** Face detection alone is NOT reliable enough for webcam region detection. Real reaction videos have edge cases that break naive face detection:

- Tiny corner cams (<200px)
- Profile view, looking off-screen, head tilted
- Dark rooms, colored LEDs, sunglasses, hoods
- VTubers / anime avatars / heavy filters
- Face partially off-frame
- Multi-person cams / guest boxes
- Faces appearing in the *content being watched* (not the webcam)

**Our approach: Multi-signal hybrid detection with user confirmation**

##### Step 1: Multi-Frame Sampling + Consensus Clustering

```python
def detect_webcam_region(video_path, sample_count=20):
    """
    Sample frames across video, detect faces, cluster by position.
    Persistent clusters = likely webcam. Transient detections = content faces.
    """
    cap = cv2.VideoCapture(video_path)
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    
    all_detections = []
    
    for i in range(sample_count):
        frame_pos = int(i * total_frames / sample_count)
        cap.set(cv2.CAP_PROP_POS_FRAMES, frame_pos)
        ret, frame = cap.read()
        if not ret:
            continue
        
        # Use OpenCV DNN face detector (NOT Haar cascades)
        faces = detect_faces_dnn(frame)
        
        for face in faces:
            all_detections.append({
                'frame': i,
                'bbox': face,
                'center': get_center(face)
            })
    
    cap.release()
    
    # Cluster detections by spatial proximity
    clusters = cluster_detections_by_position(all_detections)
    
    # Filter: keep only clusters that appear in 50%+ of sampled frames
    persistent_clusters = [c for c in clusters if c['frame_count'] >= sample_count * 0.5]
    
    return persistent_clusters
```

**Why this works:** Faces in the watched content move around and don't persist in the same screen position. Webcam faces stay in roughly the same corner across the whole video.

##### Step 2: Corner Prior + Static ROI Scoring

Reaction webcams are almost always in corners. Score candidate regions:

```python
def score_webcam_candidate(cluster, frame_width, frame_height):
    score = 0
    cx, cy = cluster['center']
    
    # Corner proximity (webcams are usually in corners)
    corner_distances = [
        distance((cx, cy), (0, 0)),                    # top-left
        distance((cx, cy), (frame_width, 0)),          # top-right
        distance((cx, cy), (0, frame_height)),         # bottom-left
        distance((cx, cy), (frame_width, frame_height)) # bottom-right
    ]
    min_corner_dist = min(corner_distances)
    score += (1 - min_corner_dist / max_diagonal) * 30  # up to 30 points
    
    # Persistence score (appears in more frames = more likely webcam)
    score += cluster['frame_count'] * 2  # up to 40 points for 20 frames
    
    # Size consistency (webcam region stays same size)
    size_variance = cluster['bbox_size_variance']
    score += (1 - min(size_variance, 1)) * 20  # up to 20 points
    
    # Position stability (webcam doesn't jump around)
    position_variance = cluster['position_variance']
    score += (1 - min(position_variance, 1)) * 10  # up to 10 points
    
    return score
```

##### Step 3: Motion/Texture Validation

Verify the candidate region looks like a webcam (has motion, isn't blank):

```python
def validate_webcam_roi(video_path, roi, sample_frames=5):
    """
    Check that ROI has characteristics of a webcam:
    - Has motion (person moving)
    - Has texture/edges (not blank/solid color)
    - Isn't just static UI
    """
    cap = cv2.VideoCapture(video_path)
    
    motion_scores = []
    prev_roi_frame = None
    
    for i in range(sample_frames):
        # Sample consecutive frames to detect motion
        ret, frame = cap.read()
        if not ret:
            break
        
        roi_frame = frame[roi['y']:roi['y']+roi['h'], roi['x']:roi['x']+roi['w']]
        
        if prev_roi_frame is not None:
            # Calculate frame difference (motion)
            diff = cv2.absdiff(roi_frame, prev_roi_frame)
            motion_score = np.mean(diff)
            motion_scores.append(motion_score)
        
        prev_roi_frame = roi_frame.copy()
    
    cap.release()
    
    avg_motion = np.mean(motion_scores) if motion_scores else 0
    
    # Webcam should have SOME motion (person breathing, moving)
    # but not extreme motion (that might be video content)
    return 5 < avg_motion < 50  # tunable thresholds
```

##### Step 4: User Confirmation (Critical for V1 Reliability)

**Always show the detected region and let user confirm/adjust:**

```
┌─────────────────────────────────────────────────────────┐
│  Webcam Region Detection                                │
├─────────────────────────────────────────────────────────┤
│                                                         │
│  ┌─────────────────────────────────────────────────┐   │
│  │                                                 │   │
│  │   [Desktop content area]                        │   │
│  │                                                 │   │
│  │                              ┌──────────┐      │   │
│  │                              │ [WEBCAM] │      │   │
│  │                              │ detected │      │   │
│  │                              └──────────┘      │   │
│  └─────────────────────────────────────────────────┘   │
│                                                         │
│  ✓ Webcam region auto-detected                         │
│  Confidence: High (face found in 18/20 frames)         │
│                                                         │
│  ┌─────────────┐ ┌─────────────┐ ┌─────────────┐       │
│  │[Looks Good] │ │  [Adjust]   │ │ [Re-detect] │       │
│  └─────────────┘ └─────────────┘ └─────────────┘       │
│                                                         │
│  💡 Tip: If wrong, click [Adjust] and drag the corners │
└─────────────────────────────────────────────────────────┘
```

**If detection fails or confidence is low:**

```
│  ⚠ Could not auto-detect webcam region                 │
│  Please draw the webcam area manually                  │
│                                                         │
│  ┌─────────────┐ ┌─────────────┐                       │
│  │[Draw Region]│ │ [Re-detect] │                       │
│  └─────────────┘ └─────────────┘                       │
```

##### Face Detector Choice

**Use OpenCV DNN face detector, NOT Haar cascades:**

```python
# Load the more robust DNN model
modelFile = "res10_300x300_ssd_iter_140000.caffemodel"
configFile = "deploy.prototxt"
net = cv2.dnn.readNetFromCaffe(configFile, modelFile)

def detect_faces_dnn(frame, confidence_threshold=0.5):
    """OpenCV DNN face detector - much more robust than Haar"""
    h, w = frame.shape[:2]
    blob = cv2.dnn.blobFromImage(
        frame, 1.0, (300, 300), (104.0, 177.0, 123.0)
    )
    net.setInput(blob)
    detections = net.forward()
    
    faces = []
    for i in range(detections.shape[2]):
        confidence = detections[0, 0, i, 2]
        if confidence > confidence_threshold:
            box = detections[0, 0, i, 3:7] * np.array([w, h, w, h])
            faces.append(box.astype(int))
    
    return faces
```

Haar cascades are unreliable. OpenCV DNN (ResNet SSD) is significantly better and still runs locally without heavy dependencies.

**Alternative:** MediaPipe Face Detection is even better but adds a dependency. For V1, OpenCV DNN is sufficient.

##### Detection Pipeline Summary

```
┌─────────────────────────────────────────────────────────┐
│                 WEBCAM DETECTION PIPELINE               │
├─────────────────────────────────────────────────────────┤
│                                                         │
│  1. Sample 20 frames across video                       │
│              ↓                                          │
│  2. Run DNN face detection on each frame                │
│              ↓                                          │
│  3. Cluster detections by screen position               │
│              ↓                                          │
│  4. Filter: keep clusters appearing in 50%+ frames      │
│     (removes faces in watched content)                  │
│              ↓                                          │
│  5. Score candidates:                                   │
│     - Corner proximity (+30 pts)                        │
│     - Frame persistence (+40 pts)                       │
│     - Size consistency (+20 pts)                        │
│     - Position stability (+10 pts)                      │
│              ↓                                          │
│  6. Validate top candidate (motion check)               │
│              ↓                                          │
│  7. Show to user for confirmation                       │
│     [Looks Good] [Adjust] [Re-detect]                   │
│              ↓                                          │
│  8. If no candidates / low confidence:                  │
│     → Manual region drawing fallback                    │
│                                                         │
└─────────────────────────────────────────────────────────┘
```

##### What We Store

Once confirmed (auto or manual), save the region:
- Per-file: remember region for this specific video
- Optionally: save as user's default layout (if they always use same OBS scene)

#### Processing Pipeline

```
┌─────────────────┐     ┌─────────────────┐     ┌─────────────────┐
│  Video File     │────▶│  OpenCV         │────▶│  Python         │
│  (input.mp4)    │     │  Analysis       │     │  Edit Planning  │
└─────────────────┘     └─────────────────┘     └─────────────────┘
                               │                        │
                               ▼                        ▼
                        ┌─────────────────┐     ┌─────────────────┐
                        │  - Webcam region│     │  Edit Plan      │
                        │  - Scene changes│     │  - Cut list     │
                        │  - Face positions│    │  - Zoom KFs     │
                        └─────────────────┘     └─────────────────┘
                                                        │
                                                        ▼
                                                ┌─────────────────┐
                                                │  FFmpeg         │
                                                │  (single call)  │
                                                └─────────────────┘
                                                        │
                                                        ▼
                                                ┌─────────────────┐
                                                │  Final Video    │
                                                │  (output.mp4)   │
                                                └─────────────────┘
```

1. **OpenCV analyzes** → detects webcam region, scene changes, validates faces
2. **Python plans edit** → generates cut list + zoom keyframes using detected regions
3. **FFmpeg exports** → single CLI call with filter_complex

#### FFmpeg Filter Construction

**We use crop+scale, NOT zoompan.** zoompan is designed for Ken Burns effects and recalculates per-frame, making exports extremely slow (5-15 fps). crop+scale is hardware-accelerated and exports at 60-200+ fps.

**Our approach: Instant zoom snaps via segment-based crop+scale**

Each zoom keyframe defines a crop rectangle. We split the video at keyframe boundaries and apply simple crop+scale per segment:

```python
def build_segment_filters(edit_plan):
    """
    Build FFmpeg filter for segment-based crop+scale.
    Each segment has a fixed crop rect - no per-frame calculation.
    """
    segments = []
    
    for i, segment in enumerate(edit_plan['segments']):
        # Calculate crop rect from zoom level and focus point
        crop_w = int(frame_width / segment['scale'])
        crop_h = int(frame_height / segment['scale'])
        crop_x = int(segment['focus_x'] * frame_width - crop_w / 2)
        crop_y = int(segment['focus_y'] * frame_height - crop_h / 2)
        
        # Clamp to frame bounds
        crop_x = max(0, min(crop_x, frame_width - crop_w))
        crop_y = max(0, min(crop_y, frame_height - crop_h))
        
        segments.append({
            'start': segment['start'],
            'end': segment['end'],
            'crop': f"crop={crop_w}:{crop_h}:{crop_x}:{crop_y}",
            'scale': f"scale={output_width}:{output_height}"
        })
    
    return segments

def build_ffmpeg_command(edit_plan, input_file, output_file):
    """
    Single FFmpeg call with trim+crop+scale per segment, then concat.
    """
    filter_parts = []
    concat_inputs = []
    
    for i, seg in enumerate(edit_plan['segments']):
        # Trim to segment, crop to zoom rect, scale to output
        filter_parts.append(
            f"[0:v]trim=start={seg['start']}:end={seg['end']},setpts=PTS-STARTPTS,"
            f"{seg['crop']},{seg['scale']}[v{i}]"
        )
        filter_parts.append(
            f"[0:a]atrim=start={seg['start']}:end={seg['end']},asetpts=PTS-STARTPTS[a{i}]"
        )
        concat_inputs.append(f"[v{i}][a{i}]")
    
    # Concat all segments
    concat_filter = f"{''.join(concat_inputs)}concat=n={len(edit_plan['segments'])}:v=1:a=1[outv][outa]"
    filter_parts.append(concat_filter)
    
    filter_complex = ';'.join(filter_parts)
    
    return [
        'ffmpeg', '-i', input_file,
        '-filter_complex', filter_complex,
        '-map', '[outv]', '-map', '[outa]',
        '-c:v', 'libx264', '-preset', 'fast', '-crf', '18',
        '-c:a', 'aac', '-b:a', '192k',
        output_file
    ]
```

**Why crop+scale over zoompan:**

| | zoompan | crop+scale |
|--|---------|------------|
| Speed | 5-15 fps (slow) | 60-200+ fps |
| 1-hour export | 2-6 hours | 10-20 minutes |
| GPU acceleration | No | Yes |
| Complexity | Per-frame expressions | Simple rects |

**Zoom transitions are instant snaps** — no smooth animations. This is standard for reaction content and keeps exports fast.

**Segment structure:**
```python
segment = {
    'start': 10.5,           # segment start time
    'end': 25.3,             # segment end time  
    'scale': 1.3,            # zoom level (1.0 = no zoom, 1.5 = 50% zoom)
    'focus_x': 0.75,         # focus point X (0-1, where to center zoom)
    'focus_y': 0.6,          # focus point Y (0-1)
}
```

#### Performance Targets (crop+scale)

| Video Length | OpenCV Analysis | FFmpeg Export | Total |
|--------------|-----------------|---------------|-------|
| 10 min | ~10s | ~1-2 min | ~2 min |
| 30 min | ~20s | ~3-5 min | ~5 min |
| 60 min | ~30s | ~8-12 min | ~12 min |

Export is fast because crop+scale is hardware-accelerated. No per-frame expression evaluation like zoompan.

### 3.7 Export

Export is driven by the FFmpeg command built from the edit plan:

* apply cut list
* apply zoom keyframes
* output final long-form file

No additional edits.

---

## 4) Shared Foundations

### 4.1 Audio Device + Track Handling

* Live mode uses device capture sources
* Editor mode uses file track extraction
* Both map mic vs desktop explicitly

### 4.2 Configuration (Centralized)

Everything tunable goes into config:

* silence thresholds
* RMS sampling rate
* spike detection thresholds
* zoom caps and ranges
* chat pacing parameters
* chat style knobs

No magic numbers scattered across the codebase.

### 4.4 OpenRouter Integration & Model Selection

**Why OpenRouter:**
* Single API, 300+ models from multiple providers
* Built-in fallback routing — if primary model fails, auto-routes to backup
* No markup on provider pricing
* OpenAI-compatible SDK — minimal code changes
* Pay only for successful runs when fallback is enabled

#### Model Comparison for Chat Generation

Your use case needs: fast streaming, good creative/conversational output, reasonable context window (2-3K tokens per request). Here's the landscape:

| Model | Input $/M | Output $/M | Context | Speed | Quality | Best For |
|-------|-----------|------------|---------|-------|---------|----------|
| **Gemini 2.5 Flash Lite** | $0.10 | $0.40 | 1M | ⚡⚡⚡ | Good | **Budget primary** — best value |
| **Gemini 2.5 Flash** | $0.30 | $2.50 | 1M | ⚡⚡⚡ | Great | Higher quality, still cheap |
| **Gemini 3 Flash Preview** | $0.50 | $3.00 | 1M | ⚡⚡ | Excellent | Best reasoning, slightly slower |
| **Grok 4.1 Fast** | $0.20 | $0.50 | 2M | ⚡⚡⚡ | Great | **Best overall value** — huge context |
| **DeepSeek V3.2** | $0.24 | $0.38 | 164K | ⚡⚡ | Great | Cheapest output, good quality |
| **Kimi K2.5** | $0.50 | $2.40 | 131K | ⚡⚡ | Great | Strong reasoning, multimodal |
| **GPT-4o-mini** | $0.15 | $0.60 | 128K | ⚡⚡⚡ | Good | Reliable fallback |
| **Qwen3-235B** | $0.20 | $0.60 | 128K | ⚡⚡ | Great | Open-source alternative |
| **Llama 4 Maverick** | $0.20 | $0.60 | 1M | ⚡⚡ | Good | Meta's flagship |

#### Recommended Configuration

**Primary: Grok 4.1 Fast**
- Best price/performance ratio ($0.20/$0.50)
- 2M token context window (overkill but nice headroom)
- Fast inference, good for streaming
- Currently sometimes **free on OpenRouter** (promotional)

**Fallback chain:**
1. `x-ai/grok-4.1-fast` — primary
2. `google/gemini-2.5-flash-lite` — ultra-cheap backup
3. `deepseek/deepseek-v3.2` — cheapest output tokens
4. `openai/gpt-4o-mini` — reliable last resort

**OpenRouter Configuration:**
```python
from openai import OpenAI

client = OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=OPENROUTER_API_KEY,
)

response = client.chat.completions.create(
    model="x-ai/grok-4.1-fast",
    messages=[...],
    stream=True,
    extra_body={
        "route": "fallback",
        "models": [
            "x-ai/grok-4.1-fast",
            "google/gemini-2.5-flash-lite",
            "deepseek/deepseek-v3.2",
            "openai/gpt-4o-mini"
        ]
    }
)
```

**Alternative configurations:**

*Ultra-budget mode:*
1. `google/gemini-2.5-flash-lite` ($0.10/$0.40)
2. `deepseek/deepseek-v3.2` ($0.24/$0.38)

*Quality-first mode:*
1. `google/gemini-3-flash-preview` ($0.50/$3.00)
2. `x-ai/grok-4.1-fast` ($0.20/$0.50)

**Transcription:**
* **faster-whisper only** — 4-8x faster than original Whisper, identical accuracy
* `base` model recommended for real-time use

### 4.5 Cost Estimation

**Assumptions for 1-hour reaction session:**
* Chat generation every 5-10 seconds average → ~400-700 requests/hour
* Average prompt size: ~2,000 tokens (context + instructions)
* Average output: ~100 tokens (3-6 short chat lines)
* Checkpoint summaries: 12 per hour (every 5 min)

#### Per-Session Cost by Model

| Model | Input Cost | Output Cost | Checkpoints | **Total/Hour** |
|-------|------------|-------------|-------------|----------------|
| **Grok 4.1 Fast** | $0.24 | $0.03 | $0.01 | **$0.28** |
| Gemini 2.5 Flash Lite | $0.12 | $0.02 | $0.01 | **$0.15** |
| DeepSeek V3.2 | $0.29 | $0.02 | $0.01 | **$0.32** |
| Gemini 2.5 Flash | $0.36 | $0.15 | $0.02 | **$0.53** |
| Gemini 3 Flash Preview | $0.60 | $0.18 | $0.02 | **$0.80** |
| GPT-4o-mini | $0.18 | $0.04 | $0.01 | **$0.23** |

*Calculation: 600 requests × 2K input tokens = 1.2M input; 600 × 100 output = 60K output*

#### Monthly Estimates (20 hours of reactions)

| Model | Monthly Cost |
|-------|--------------|
| Gemini 2.5 Flash Lite | ~$3 |
| GPT-4o-mini | ~$5 |
| **Grok 4.1 Fast** | **~$6** |
| DeepSeek V3.2 | ~$6 |
| Gemini 2.5 Flash | ~$11 |
| Gemini 3 Flash Preview | ~$16 |

**Bottom line:** With Grok 4.1 Fast or Gemini Flash Lite, you're looking at **$3-6/month** for 20 hours of reactions. Even the "premium" option (Gemini 3 Flash) is only ~$16/month.

**Cost controls in UI:**
* Display estimated session cost in real-time
* Set monthly budget cap with warnings
* Show cost-per-model comparison
* Alert when switching to fallback (may affect quality/cost)

### 4.6 Failure Modes & Graceful Degradation

| Failure | Behavior |
|---------|----------|
| Gemini rate limited | Switch to fallback LLM, continue generating |
| All LLMs unavailable | Chat goes silent, log error, retry every 30s |
| Whisper falls behind | Skip chunks to catch up, prioritize recency over completeness |
| WebSocket disconnects | Overlay shows "reconnecting...", auto-retry |
| YouTube transcript unavailable | Fall back to Whisper-only mode |
| Checkpoint generation fails | Continue with rolling window only |

System should never crash — degrade gracefully and recover automatically.

### 4.7 Prompt Templates (Versioned)

Prompts are critical to chat quality. Store them in a dedicated directory with version control.

```
live_reaction_editor/
├── prompts/
│   ├── v1/
│   │   ├── chat_generation.txt     # main chat generation prompt
│   │   ├── checkpoint_summary.txt  # periodic summary extraction
│   │   └── running_facts.txt       # structured state extraction
│   └── current -> v1/              # symlink to active version
```

**Chat Generation Prompt Structure:**
```
SYSTEM:
You are simulating a live Twitch/YouTube chat for a reaction stream. Generate 3-6 short chat messages that feel authentic. Each message should be from a different "chatter" with varied styles.

CONTEXT:
- Content type: {content_type_hint}
- Video title: {video_title}
- Current intensity: {intensity}
- Pacing mode: {pacing_mode}

WHAT'S HAPPENING NOW (last 30 seconds):
Reactor: {recent_mic_transcript}
Content: {recent_desktop_transcript}

UPCOMING IN CONTENT (next 30 seconds):
{upcoming_transcript_if_available}

SESSION MEMORY:
{checkpoint_summaries}
{running_facts}

RECENT CHAT (don't repeat):
{last_50_chat_lines}

STYLE SETTINGS:
- Roast level: {roast_level}/3
- Question frequency: {question_freq}
- Hype bias: {hype_bias}

Generate chat lines now. One per line. No labels, no JSON.
```

**Checkpoint Summary Prompt:**
```
Summarize the last 5 minutes of this reaction stream. Extract:
1. Key events or moments
2. Characters/people mentioned
3. Reactor's predictions or opinions
4. Any jokes or recurring themes
5. Things chat teased the reactor about

Be brief — max 5 bullet points.

TRANSCRIPT:
{last_5_min_transcript}
```

**Why versioned prompts:**
* A/B test different prompt strategies
* Roll back if quality degrades
* Track what works over time
* Share effective prompts with community

### 4.8 Observability (Mandatory)

Without this, you'll chase ghosts.

**Live Chat Logs:**
* Transcription latency (Whisper chunk → text)
* Chat request rate (requests/min)
* Chat line rate (lines/min) 
* LLM latency (request → first token)
* Provider in use (which model served request)
* Repetition rejection count
* Checkpoint generation times
* Transcript sync confidence scores
* Token usage per request
* Estimated cost per session (running total)

**Editor Logs:**
* Analysis time per phase
* Number of cuts generated
* Zoom event count
* Average zoom level
* Export time
* Output file size

**Dashboard (optional but recommended):**
* Simple local web dashboard showing real-time metrics
* Helps tune pacing and identify issues during testing

### 4.9 Testing & Validation Strategy

**Chat Quality Validation:**

There's no automated test for "does this chat feel human." Validation is manual but structured:

1. **Smoke test:** Run 5-minute session, verify chat appears and reacts
2. **Context test:** Reference something from 10+ minutes ago, verify chat remembers
3. **Transcript sync test:** Pause, rewind, skip — verify chat context stays coherent
4. **Pacing test:** Quiet moments have slow chat, hype moments have bursts
5. **Variety test:** Run 30-min session, check for repetition or stuck patterns
6. **Edge cases:** Test with music-heavy content, foreign language, silence

**Test recordings library:**
* Maintain 2-3 sample reaction recordings (various content types)
* Use same recordings for regression testing after prompt changes
* Include: podcast reaction, movie reaction, gameplay reaction

**Editor Validation (partially automatable):**

1. **Cut accuracy:** Export with cuts, manually verify no clipped words
2. **Zoom smoothness:** Visual inspection — no jarring jumps, smooth easing
3. **Desktop visibility:** During desktop-active segments, verify zoom ≤1.2x
4. **Determinism:** Run same input twice, verify byte-identical output
5. **Performance:** 1-hour video should process in <10 minutes on reasonable hardware

**Regression testing:**
* After any change to cut logic or zoom engine, re-run test recordings
* Compare output frame-by-frame if needed (`ffmpeg -i out1.mp4 -i out2.mp4 -filter_complex "blend=difference"`)

### 4.10 Configuration: File + UI Exposure

All settings live in config files with sane defaults, AND are exposed in the Tauri app UI.

**Config file:** `config.yaml` with `config.defaults.yaml` shipped in repo

**UI exposes:**
* Audio device selection
* Chat style knobs (roast level, question frequency, etc.)
* Silence thresholds
* Zoom intensity ranges
* Overlay position and opacity
* YouTube URL input + sync controls

**Note:** Users do NOT manage API keys. All LLM calls route through our backend service (see Section 4.12).

### 4.11 UI Framework: Tauri (Locked)

The desktop application uses **Tauri** — not Electron, not Python native UI.

**Why Tauri over Electron:**

| | Electron | Tauri |
|--|----------|-------|
| Bundle size | ~150-200MB | ~10-20MB |
| Memory usage | High (Chromium per window) | Low (native webview) |
| Startup time | Slower | Fast |
| Transparent windows | Yes | Yes |
| Web tech for UI | Yes | Yes |

Reactors are already running OBS, games/videos, and now this app. Memory matters. Tauri uses the system's native webview instead of bundling Chromium.

#### Full UI Structure

The app has multiple views/windows:

| View | Type | Purpose |
|------|------|---------|
| **Live Chat Control** | Main window tab | Start/stop chat, device selection, style knobs, transcript paste, usage meter |
| **Video Editor** | Main window tab | Load video, configure tracks, preview cuts/zooms, export |
| **Dashboard** | Main window tab | Usage stats, session history, subscription status |
| **Settings** | Main window tab | Account, preferences, hotkeys, overlay config |
| **Transparent Overlay** | Separate window | Floating chat display (always-on-top, click-through) |

#### Live Chat Control View

```
┌─────────────────────────────────────────────────────────┐
│  [Live Chat] [Video Editor] [Dashboard] [Settings]      │
├─────────────────────────────────────────────────────────┤
│                                                         │
│  Audio Devices                                          │
│  ┌─────────────────┐  ┌─────────────────┐              │
│  │ Mic: Blue Yeti ▼│  │ Desktop: VB-Audio│              │
│  └─────────────────┘  └─────────────────┘              │
│                                                         │
│  Video Context (Optional)                               │
│  ┌─────────────────────────────────────────────────┐   │
│  │ YouTube URL: [________________________] [Fetch] │   │
│  │ Paste transcript here...                        │   │
│  │ [                                             ] │   │
│  └─────────────────────────────────────────────────┘   │
│                                                         │
│  Chat Style                                             │
│  Roast Level:    [■■■□□] 3/5                           │
│  Question Freq:  [■■□□□] 2/5                           │
│  Hype Bias:      [■■■■□] 4/5                           │
│                                                         │
│  ┌─────────────────────────────────────────────────┐   │
│  │           [ ▶ START LIVE CHAT ]                 │   │
│  └─────────────────────────────────────────────────┘   │
│                                                         │
│  Usage: 8.5 / 15 hours this month          [Upgrade]   │
│  ▓▓▓▓▓▓▓▓▓▓▓▓▓▓░░░░░░ 57%                              │
└─────────────────────────────────────────────────────────┘
```

#### Video Editor View

```
┌─────────────────────────────────────────────────────────┐
│  [Live Chat] [Video Editor] [Dashboard] [Settings]      │
├─────────────────────────────────────────────────────────┤
│                                                         │
│  ┌─────────────────────────────────────────────────┐   │
│  │                                                 │   │
│  │              VIDEO PREVIEW                      │   │
│  │   [Desktop]              ┌─ ─ ─ ─ ─┐           │   │
│  │                          │ webcam  │           │   │
│  │                          │ region  │           │   │
│  │                          └─ ─ ─ ─ ─┘           │   │
│  │   [━━━━━━━━━━●━━━━━━━━━━━━━━━━━] 12:34 / 45:20 │   │
│  └─────────────────────────────────────────────────┘   │
│                                                         │
│  Track Configuration                                    │
│  ┌──────────────┐  ┌──────────────┐                    │
│  │ Mic Track: 1▼│  │ Desktop: 2  ▼│                    │
│  └──────────────┘  └──────────────┘                    │
│                                                         │
│  Webcam Region                                          │
│  ✓ Auto-detected (18/20 frames, high confidence)       │
│  ┌────────────┐ ┌────────────┐ ┌────────────┐          │
│  │[Looks Good]│ │  [Adjust]  │ │ [Re-detect]│          │
│  └────────────┘ └────────────┘ └────────────┘          │
│                                                         │
│  Edit Settings                                          │
│  Silence Threshold: [■■■□□] -35dB                      │
│  Min Cut Length:    [■■□□□] 0.5s                       │
│  Zoom Intensity:    [■■■■□] High                       │
│  Desktop Zoom Cap:  [1.2x]                             │
│                                                         │
│  ┌─────────────┐ ┌─────────────┐ ┌─────────────┐       │
│  │ [Analyze]   │ │ [Preview]   │ │ [Export]    │       │
│  └─────────────┘ └─────────────┘ └─────────────┘       │
│                                                         │
│  Exports this month: 1 / 3 (Free tier)     [Upgrade]   │
└─────────────────────────────────────────────────────────┘
```

**If detection fails:**
```
│  Webcam Region                                          │
│  ⚠ Could not auto-detect (no persistent face found)    │
│  ┌────────────┐ ┌────────────┐                         │
│  │[Draw Region]│ │ [Re-detect]│                         │
│  └────────────┘ └────────────┘                         │
```

#### Dashboard View

```
┌─────────────────────────────────────────────────────────┐
│  [Live Chat] [Video Editor] [Dashboard] [Settings]      │
├─────────────────────────────────────────────────────────┤
│                                                         │
│  Current Plan: Starter ($9/mo)             [Upgrade]    │
│                                                         │
│  This Month                                             │
│  ┌─────────────────┐  ┌─────────────────┐              │
│  │ Live Chat Hours │  │ Editor Exports  │              │
│  │     8.5 / 15    │  │     4 / ∞       │              │
│  │   ▓▓▓▓▓▓░░░░    │  │                 │              │
│  └─────────────────┘  └─────────────────┘              │
│                                                         │
│  Recent Sessions                                        │
│  ┌─────────────────────────────────────────────────┐   │
│  │ Jan 30 - Horror Movie Reaction    1.2 hrs       │   │
│  │ Jan 28 - Gaming Stream            2.5 hrs       │   │
│  │ Jan 25 - Podcast React            0.8 hrs       │   │
│  └─────────────────────────────────────────────────┘   │
│                                                         │
│  Recent Exports                                         │
│  ┌─────────────────────────────────────────────────┐   │
│  │ horror_reaction_edited.mp4       45:20  Jan 30  │   │
│  │ gaming_highlights.mp4            32:15  Jan 28  │   │
│  └─────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────┘
```

#### App Architecture

```
┌─────────────────────────────────────────────────────────┐
│                    Tauri App                            │
│  ┌────────────────────────────────┐ ┌────────────────┐ │
│  │      Main Window               │ │   Overlay      │ │
│  │  ┌────┬────┬────┬────┐        │ │   Window       │ │
│  │  │Live│Edit│Dash│Set │ (tabs) │ │  (transparent) │ │
│  │  └────┴────┴────┴────┘        │ │                │ │
│  │                                │ │  - Chat lines  │ │
│  │  [Current view content]        │ │  - Draggable   │ │
│  │                                │ │  - Click-thru  │ │
│  └────────────────────────────────┘ └────────────────┘ │
│                                                         │
│  Rust Backend                                           │
│  - Window management                                    │
│  - Hotkey handling (global)                            │
│  - Auth/subscription state                             │
│  - Python process management                           │
└─────────────────────────────────────────────────────────┘
         │
         │ spawns/communicates (WebSocket + stdin/stdout)
         ▼
┌─────────────────────────────────────────────────────────┐
│  Python Backend (core/)                                 │
│  - Audio capture + faster-whisper                      │
│  - Chat generation (via our API)                       │
│  - Video analysis + FFmpeg export                      │
│  - WebSocket server for overlay                        │
└─────────────────────────────────────────────────────────┘
```

### 4.12 Business Model & Subscription Tiers

**Users do NOT provide their own API keys.** All LLM calls route through our backend service. This enables:
- Usage tracking and tier enforcement
- No API key management for users
- Consistent experience across all users
- Revenue model that scales with usage

#### Cost Economics

**Our LLM cost:** ~$0.28/hour (Grok 4.1 Fast primary via OpenRouter)

This includes:
- ~600 chat generation requests/hour
- ~12 checkpoint summaries/hour
- Fallback usage when primary unavailable

#### Subscription Tiers

| Tier | Monthly | Included Hours | Effective $/hr | Overage | Editor Exports |
|------|---------|----------------|----------------|---------|----------------|
| **Free** | $0 | 2 hours | — | Can't exceed | 3/month, 10 min max |
| **Starter** | $9 | 15 hours | $0.60 | $0.75/hr | Unlimited, unlimited length |
| **Pro** | $29 | 60 hours | $0.48 | $0.60/hr | Unlimited + AI features |
| **Unlimited** | $79 | Unlimited | — | — | Unlimited + AI features + priority |

**Target users:**
- **Free:** Trying it out, 2-3 test sessions
- **Starter:** Hobbyist, 3-4 reaction videos per week (~1 hr each)
- **Pro:** Regular creator, daily use, wants AI shorts/titles
- **Unlimited:** Power user, streamer running it constantly

#### Overage Handling

When users approach/exceed their tier's hour cap:
- **80% usage:** In-app warning, "You've used 12 of 15 hours"
- **100% usage:** 
  - Free tier: Hard stop, must wait for next month or upgrade
  - Paid tiers: Allow overage at per-hour rate, charge at end of billing cycle
- Upgrade prompts shown contextually (not annoying popups)

#### Margin Analysis

| Tier | Our Cost | Revenue | Margin |
|------|----------|---------|--------|
| Starter (15 hrs used) | $4.20 | $9 | 53% |
| Starter overage (1 hr) | $0.28 | $0.75 | 63% |
| Pro (60 hrs used) | $16.80 | $29 | 42% |
| Pro overage (1 hr) | $0.28 | $0.60 | 53% |
| Unlimited (100 hrs) | $28 | $79 | 65% |

Healthy margins across all tiers, with Unlimited being most profitable for heavy users.

#### Free Tier Limitations

**Live Chat:**
- 2 hours/month (enough for 2-3 test sessions)
- Hard cap, no overage option
- Full feature access during those hours

**Editor:**
- 3 exports per month
- Max 10 minutes per export
- No watermark (we want them to share and promote)
- Full cut + zoom features

#### Paid-Only Features (Pro+)

These features gated to Pro tier and above:
- AI shorts generation
- AI title generation
- AI thumbnail generation
- AI metadata/tags generation
- Advanced analytics and insights
- Priority support (Unlimited only)

#### Backend Architecture: Vercel + Supabase + Stripe

We use a modern SaaS stack that minimizes custom infrastructure:

```
┌─────────────────────────────────────────────────────────┐
│                      FRONTEND                           │
│                                                         │
│  Vercel (Next.js)                                       │
│  - Marketing pages (/, /pricing, /download)             │
│  - Web app (/login, /dashboard, /settings)              │
│  - Stripe checkout redirect                             │
└─────────────────────────────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────┐
│                      BACKEND                            │
│                                                         │
│  Supabase                                               │
│  - Auth (email + Google OAuth)                          │
│  - Postgres DB (users, subscriptions, usage)            │
│  - Row-level security                                   │
│                                                         │
│  + Edge Function or Separate API (Railway/Fly.io)       │
│  - LLM proxy to OpenRouter                              │
│  - Usage tracking                                       │
│  - Stripe webhooks                                      │
└─────────────────────────────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────┐
│                    PAYMENTS                             │
│                                                         │
│  Stripe                                                 │
│  - Subscriptions (Free/Starter/Pro/Unlimited)           │
│  - Customer portal (manage billing)                     │
│  - Webhooks → update DB                                 │
└─────────────────────────────────────────────────────────┘
```

**Why This Stack:**

| Service | Purpose | Why |
|---------|---------|-----|
| **Supabase Auth** | Email + OAuth | Don't build auth yourself — ready in minutes |
| **Supabase Postgres** | User data, subscriptions, usage | Real SQL, relational data, RLS built-in |
| **Vercel** | Next.js hosting | Zero-config deploys, preview deploys per PR |
| **Stripe** | Payments | Industry standard, handles complexity |
| **LLM Proxy (Railway/Fly.io)** | Streaming LLM calls | Supabase Edge Functions have timeout limits |

#### Database Schema

```sql
-- Supabase handles auth.users automatically

create table public.profiles (
  id uuid references auth.users primary key,
  email text,
  tier text default 'free',
  stripe_customer_id text,
  created_at timestamptz default now()
);

create table public.subscriptions (
  id uuid primary key default gen_random_uuid(),
  user_id uuid references public.profiles,
  stripe_subscription_id text,
  tier text not null,
  status text not null, -- active, canceled, past_due
  current_period_start timestamptz,
  current_period_end timestamptz,
  created_at timestamptz default now()
);

create table public.usage (
  id uuid primary key default gen_random_uuid(),
  user_id uuid references public.profiles,
  month date not null, -- first of month
  chat_seconds integer default 0,
  export_count integer default 0,
  export_seconds integer default 0,
  unique(user_id, month)
);

-- Row Level Security
alter table public.profiles enable row level security;
alter table public.subscriptions enable row level security;
alter table public.usage enable row level security;

-- Users can only read their own data
create policy "Users can view own profile" on public.profiles
  for select using (auth.uid() = id);

create policy "Users can view own subscription" on public.subscriptions
  for select using (auth.uid() = user_id);

create policy "Users can view own usage" on public.usage
  for select using (auth.uid() = user_id);
```

#### Infrastructure Cost Estimate

| Service | Free Tier | When You Pay | Estimated at Scale |
|---------|-----------|--------------|-------------------|
| **Vercel** | 100GB bandwidth, unlimited deploys | Heavy traffic | ~$20/mo |
| **Supabase** | 500MB DB, 50K MAU, 500K edge calls | Scale | ~$25/mo (Pro) |
| **Stripe** | — | 2.9% + 30¢ per transaction | Per transaction |
| **Railway** (LLM proxy) | $5 free credits/month | ~$5-20/month | ~$20/mo |

**Total at launch: $0-20/month** until you have real users.

#### Why Supabase Over SQLite

SQLite is great, but:
- You'd need to run your own server (DigitalOcean, Railway)
- You'd need to handle backups
- You'd need to add auth separately (Clerk, Auth0)
- Scaling = migrating to Postgres anyway

**Decision:** Start with Supabase. If you outgrow it or dislike vendor dependency, migrate to self-hosted Postgres later. The schema is portable.

#### Tauri App ↔ Backend Communication

```
┌────────────────┐     ┌─────────────────┐     ┌─────────────────┐
│   Tauri App    │────▶│  Next.js API    │────▶│   OpenRouter    │
│   (desktop)    │     │  or Railway     │     │    (LLMs)       │
└────────────────┘     └─────────────────┘     └─────────────────┘
        │                      │
        │                      ▼
        │              ┌─────────────────┐
        └─────────────▶│    Supabase     │
         (auth token)  │  - Auth check   │
                       │  - Usage query  │
                       │  - Tier limits  │
                       └─────────────────┘
```

1. **Desktop app login:** Opens browser → Supabase Auth → returns JWT token
2. **Token storage:** Tauri stores JWT securely (OS keyring)
3. **API calls:** Include JWT in Authorization header
4. **Usage tracking:** API increments usage, checks limits before LLM proxy
5. **Subscription changes:** Stripe webhook → update Supabase → app refreshes


### 4.13 Cross-Platform Audio Strategy (Windows/Mac)

Audio capture differs significantly between Windows and Mac. We must handle this explicitly.

#### Windows

**Microphone:** Standard WASAPI capture via `sounddevice`/`pyaudio` — works reliably.

**Desktop Audio (Loopback):**
- **WASAPI loopback** — native Windows feature, captures system audio
- Use `sounddevice` with loopback device enumeration
- May require user to select "Stereo Mix" or "What U Hear" device
- Alternative: **VB-Audio Virtual Cable** (common among streamers)

```python
# Windows loopback detection
import sounddevice as sd

def get_loopback_devices():
    devices = sd.query_devices()
    loopback = [d for d in devices 
                if 'loopback' in d['name'].lower() 
                or 'stereo mix' in d['name'].lower()
                or 'what u hear' in d['name'].lower()]
    return loopback
```

#### macOS

**Microphone:** Standard CoreAudio via `sounddevice` — works reliably.

**Desktop Audio (Loopback):**
- macOS has **no native loopback** — this is a known limitation
- **Required:** User must install a virtual audio driver:
  - **BlackHole** (free, open-source, recommended)
  - **Loopback by Rogue Amoeba** (paid, more features)
  - **Soundflower** (legacy, less maintained)

**First-run detection:**
```python
def detect_mac_loopback():
    devices = sd.query_devices()
    virtual_drivers = ['blackhole', 'loopback', 'soundflower']
    found = [d for d in devices 
             if any(v in d['name'].lower() for v in virtual_drivers)]
    
    if not found:
        return {
            'status': 'missing',
            'message': 'Desktop audio capture requires BlackHole. '
                       'Install from: https://existential.audio/blackhole/',
            'docs_url': 'https://docs.livereactioneditor.com/mac-audio-setup'
        }
    return {'status': 'ok', 'device': found[0]}
```

**UI handling:**
- On first launch (macOS), check for virtual audio driver
- If missing, show setup guide with one-click links
- Don't block app usage — just disable desktop audio features

#### Testing Strategy

| Platform | Test | Method |
|----------|------|--------|
| Windows | Mic capture | Record 5s, verify waveform |
| Windows | Desktop loopback | Play YouTube, verify capture |
| macOS | Mic capture | Record 5s, verify waveform |
| macOS | BlackHole routing | System Preferences → Audio MIDI Setup → Multi-output |
| Both | Device hot-plug | Disconnect/reconnect mid-session |
| Both | Sample rate mismatch | Mix 44.1kHz and 48kHz sources |

**CI/CD note:** Audio tests require real hardware. Use mocked audio buffers for CI, manual testing for release validation.

### 4.14 Whisper GPU/CPU Fallback Strategy

faster-whisper supports both GPU (CUDA) and CPU inference. We need graceful handling when GPU is unavailable.

#### Detection and Fallback Logic

```python
import torch
from faster_whisper import WhisperModel

def create_whisper_model(config):
    """
    Create Whisper model with automatic GPU/CPU fallback.
    """
    preferred_device = config.whisper.device  # 'auto', 'cuda', or 'cpu'
    model_size = config.whisper.model_size    # 'tiny', 'base', 'small'
    
    # Check CUDA availability
    cuda_available = torch.cuda.is_available()
    
    if preferred_device == 'auto':
        device = 'cuda' if cuda_available else 'cpu'
    elif preferred_device == 'cuda' and not cuda_available:
        log.warning("CUDA requested but unavailable, falling back to CPU")
        device = 'cpu'
    else:
        device = preferred_device
    
    # Compute type based on device
    if device == 'cuda':
        compute_type = 'float16'  # Fast GPU inference
    else:
        compute_type = 'int8'     # Optimized CPU inference
    
    # Model size adjustment for CPU
    if device == 'cpu' and model_size in ['medium', 'large']:
        log.warning(f"Model '{model_size}' too slow for real-time on CPU, using 'base'")
        model_size = 'base'
    
    log.info(f"Loading Whisper: model={model_size}, device={device}, compute={compute_type}")
    
    return WhisperModel(model_size, device=device, compute_type=compute_type)
```

#### Performance Expectations

| Model | GPU (RTX 3060) | CPU (i7-10700) | Real-time Factor |
|-------|----------------|----------------|------------------|
| tiny | ~0.02s/chunk | ~0.15s/chunk | 150x / 20x |
| base | ~0.04s/chunk | ~0.4s/chunk | 75x / 7.5x |
| small | ~0.08s/chunk | ~1.2s/chunk | 37x / 2.5x |
| medium | ~0.2s/chunk | ~4s/chunk | 15x / 0.75x ❌ |

*Chunk = 3 seconds of audio. Real-time factor must be >1x for live use.*

**CPU-only users:**
- Default to `base` model (still good accuracy)
- Warn if latency exceeds 500ms per chunk
- Suggest closing other applications
- Never use `medium` or `large` for real-time on CPU

#### UI Indicators

```
┌─────────────────────────────────────────┐
│  Transcription Engine                   │
│  ✓ GPU Acceleration: NVIDIA RTX 3060    │
│    Model: base | Latency: ~40ms         │
└─────────────────────────────────────────┘
```

or for CPU:

```
┌─────────────────────────────────────────┐
│  Transcription Engine                   │
│  ⚠ CPU Mode (no CUDA GPU detected)     │
│    Model: base | Latency: ~400ms        │
│    💡 For faster performance, use a     │
│       CUDA-compatible NVIDIA GPU        │
└─────────────────────────────────────────┘
```

### 4.15 OBS Browser Source Integration Testing

OBS Browser Source has quirks that differ from standard browsers. We must test specifically for OBS.

#### Known OBS Browser Source Limitations

| Issue | Workaround |
|-------|------------|
| **No DevTools** | Must debug in Chrome first, then test in OBS |
| **CEF-based** (Chromium Embedded) | Slightly older Chromium, avoid bleeding-edge CSS/JS |
| **WebSocket reconnection** | OBS may not auto-reconnect; implement manual retry |
| **localStorage persistence** | May not persist across OBS restarts |
| **Transparency** | Use `--enable-gpu` in custom browser args for better perf |
| **CSS custom fonts** | Must use web fonts, not system fonts |

#### Testing Checklist

**Before release, manually verify in OBS:**

- [ ] **Basic rendering:** Chat lines appear with correct styling
- [ ] **WebSocket connection:** Connects on OBS scene load
- [ ] **Reconnection:** Stop server → restart → verify auto-reconnect
- [ ] **Transparency:** Background is fully transparent in OBS preview
- [ ] **Animations:** Fade-in and scroll animations smooth at 60fps
- [ ] **Long session:** Run for 30+ minutes, no memory leaks
- [ ] **Scene switching:** Switch away and back, verify reconnection
- [ ] **OBS restart:** Close OBS, reopen, verify overlay works
- [ ] **Font rendering:** Custom fonts load correctly
- [ ] **High DPI:** Test on 4K/scaled displays

#### WebSocket Reconnection Logic

```javascript
// overlay.js - robust reconnection for OBS
class ChatConnection {
    constructor(url) {
        this.url = url;
        this.ws = null;
        this.reconnectDelay = 1000;
        this.maxReconnectDelay = 30000;
        this.connect();
    }
    
    connect() {
        this.ws = new WebSocket(this.url);
        
        this.ws.onopen = () => {
            console.log('[Chat] Connected');
            this.reconnectDelay = 1000; // Reset delay on success
        };
        
        this.ws.onclose = () => {
            console.log(`[Chat] Disconnected, retry in ${this.reconnectDelay}ms`);
            setTimeout(() => this.connect(), this.reconnectDelay);
            this.reconnectDelay = Math.min(
                this.reconnectDelay * 2, 
                this.maxReconnectDelay
            );
        };
        
        this.ws.onerror = (err) => {
            console.error('[Chat] Error:', err);
            this.ws.close();
        };
        
        this.ws.onmessage = (event) => {
            this.handleMessage(JSON.parse(event.data));
        };
    }
}
```

#### OBS-Specific CSS

```css
/* Ensure transparency works in OBS CEF */
html, body {
    background: transparent !important;
    overflow: hidden;
}

/* Use web fonts, not system fonts */
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;600&display=swap');

/* Avoid blur filters (slow in OBS) */
.chat-line {
    /* backdrop-filter: blur(10px); — DON'T USE */
    background: rgba(0, 0, 0, 0.7); /* Solid fallback */
}
```

### 4.16 Tauri Version: v2 (Updated)

**Decision: Use Tauri v2** (stable as of late 2024)

The original plan specified Tauri v1, but Tauri v2 is now stable and offers significant improvements.

#### Why Upgrade to Tauri v2

| Feature | Tauri v1 | Tauri v2 |
|---------|----------|----------|
| **Mobile support** | ❌ | ✅ iOS + Android |
| **Multi-window** | Basic | Improved API |
| **Plugin system** | Community | Official ecosystem |
| **IPC performance** | Good | 2-3x faster |
| **Security** | Good | Enhanced (capability-based) |
| **Bundle size** | ~10-15MB | ~8-12MB |

#### Migration Notes

**Breaking changes from v1 → v2:**

1. **Config format:** `tauri.conf.json` structure changed
   ```json
   // v1
   { "tauri": { "windows": [...] } }
   // v2 
   { "app": { "windows": [...] } }
   ```

2. **Rust imports:** `tauri::api` → `tauri` (flattened)

3. **JS imports:** `@tauri-apps/api` unchanged, but some submodules moved

4. **Capabilities:** New security model — must declare permissions in `capabilities/`

#### Tauri v2 Project Setup

```bash
# Create new Tauri v2 project
npm create tauri-app@latest tauri-app -- --template react-ts

# Or with Vite
npm create vite@latest tauri-app -- --template react-ts
cd tauri-app
npm install
npm install @tauri-apps/cli@latest @tauri-apps/api@latest
npx tauri init
```

#### Transparent Overlay Window (v2 Config)

```json
// src-tauri/tauri.conf.json (v2 format)
{
  "app": {
    "windows": [
      {
        "label": "main",
        "title": "LiveReactionEditor",
        "width": 900,
        "height": 700
      },
      {
        "label": "overlay",
        "title": "Chat Overlay",
        "transparent": true,
        "decorations": false,
        "alwaysOnTop": true,
        "skipTaskbar": true,
        "resizable": true,
        "width": 400,
        "height": 600,
        "url": "overlay.html"
      }
    ]
  }
}
```

---

## 5) Architecture Layout (Clean, Decoupled)

```
live_reaction_editor/
├── core/                           # Python backend
│   ├── audio/
│   │   ├── capture.py              # live mic/desktop capture
│   │   ├── ringbuffer.py           # rolling audio buffers
│   │   ├── detector.py             # rms/silence/spikes/activity
│   │   └── tracks.py               # track mapping + validation
│   ├── whisper/
│   │   ├── streaming.py            # live transcription (faster-whisper)
│   │   └── offline.py              # optional offline transcription utilities
│   ├── context/
│   │   ├── transcript_window.py    # rolling 2-3 min transcript buffer
│   │   ├── checkpoints.py          # periodic summary generation + storage
│   │   ├── running_facts.py        # structured state (characters, predictions, jokes)
│   │   ├── transcript_sync.py      # fuzzy match Whisper → provided transcript
│   │   └── youtube.py              # YouTube API metadata fetch
│   ├── chat/
│   │   ├── api_client.py           # calls our backend (NOT direct OpenRouter)
│   │   ├── prompts.py              # prompt loading + variable substitution
│   │   ├── generator.py            # generation + streaming lines
│   │   ├── pacing.py               # deterministic chat timing engine
│   │   └── dedupe.py               # anti-repeat buffer
│   ├── vision/                     # OpenCV-based video analysis
│   │   ├── region_detect.py        # auto-detect webcam region
│   │   ├── face_track.py           # face detection/tracking
│   │   ├── scene_detect.py         # scene boundary detection
│   │   └── layout_analyze.py       # detect layout changes mid-video
│   ├── video/
│   │   ├── analyzer.py             # orchestrates vision + audio analysis
│   │   ├── planner.py              # deterministic cut planner
│   │   ├── zoom.py                 # bouncy zoom engine (rms-driven)
│   │   ├── triggers.py             # desktop reference trigger word detection
│   │   ├── types.py                # edit commands + keyframes
│   │   └── exporter.py             # ffmpeg command builder + execution
│   ├── server/
│   │   ├── http.py                 # overlay hosting + metrics
│   │   └── websocket.py            # push chat lines to overlay clients
│   └── config.py                   # config loading + defaults
│
├── prompts/
│   ├── v1/
│   │   ├── chat_generation.txt
│   │   ├── checkpoint_summary.txt
│   │   └── running_facts.txt
│   └── current -> v1/              # symlink to active version
│
├── tauri-app/                      # Tauri desktop application
│   ├── src/                        # Rust backend
│   │   ├── main.rs                 # app entry, window management
│   │   ├── commands.rs             # Tauri commands (start/stop, settings)
│   │   ├── auth.rs                 # subscription/auth state
│   │   └── process.rs              # Python subprocess management
│   ├── ui/                         # Web frontend (served by Tauri)
│   │   ├── src/
│   │   │   ├── App.tsx             # main control panel
│   │   │   ├── Overlay.tsx         # transparent overlay window
│   │   │   ├── components/
│   │   │   └── styles/
│   │   ├── index.html
│   │   └── package.json
│   ├── Cargo.toml
│   └── tauri.conf.json
│
├── overlay-browser/                # OBS browser source (standalone)
│   ├── index.html
│   ├── overlay.js
│   └── styles.css
│
├── web-app/                        # Next.js frontend (Vercel)
│   ├── app/                        # App Router pages
│   │   ├── page.tsx               # Landing page
│   │   ├── pricing/page.tsx       # Pricing + checkout
│   │   ├── download/page.tsx      # Desktop app downloads
│   │   ├── login/page.tsx         # Supabase Auth UI
│   │   ├── dashboard/page.tsx     # Usage stats
│   │   └── settings/page.tsx      # Account settings
│   ├── api/                        # API routes
│   │   ├── chat/generate/route.ts # LLM proxy (if <30s) or redirect
│   │   ├── stripe/
│   │   │   ├── create-checkout/route.ts
│   │   │   ├── webhook/route.ts
│   │   │   └── create-portal/route.ts
│   │   └── usage/route.ts
│   ├── lib/
│   │   ├── supabase/              # Supabase client setup
│   │   └── stripe/                # Stripe helpers
│   ├── package.json
│   └── next.config.js
│
├── llm-proxy/                      # Separate LLM proxy (Railway/Fly.io)
│   ├── main.py                    # FastAPI server
│   ├── openrouter.py              # OpenRouter client with fallbacks
│   ├── auth.py                    # Supabase JWT validation
│   ├── usage.py                   # Usage tracking
│   ├── Dockerfile
│   └── requirements.txt
│
├── tests/
│   ├── recordings/                 # sample recordings for regression testing
│   └── test_*.py
│
├── config.defaults.yaml
├── main_live.py                    # run live chat engine + overlay server
├── main_editor.py                  # run offline auto-editor
└── requirements.txt
```

---

## 6) Implementation Order (Base First)

### Phase 1 — Live Chat MVP (Most Critical)

1. Audio capture: mic + desktop stable, device selection in UI
2. Streaming transcription with faster-whisper (base model, GPU preferred)
3. Rolling transcript window (2-3 min)
4. Checkpoint summary generation (every 5 min, keep all)
5. Running facts extraction (characters, predictions, jokes)
6. User-pasted transcript input + Whisper-based position sync
7. YouTube metadata fetch (title, description) via API
8. Pacing engine decides when to request lines
9. Backend API server (auth, usage tracking, LLM proxy to OpenRouter)
10. Single-pass generator with full context, streams plain text lines
11. Versioned prompt templates
12. **Tauri app** with control panel + transparent overlay window
13. **OBS browser source** for final recording/stream output
14. Basic observability dashboard (latency, usage, tier status)
15. Subscription tier enforcement (hour caps, upgrade prompts)

**Success =** Chat feels like real viewers who've been watching the whole session. They remember what happened, reference earlier moments, and react to what's currently happening with appropriate context. Reactor sees chat directly on their content without looking away. Cost to user is subscription-based, not per-API-call.

### Phase 2 — Deterministic Auto-Editor MVP

1. File load + track mapping (audio tracks)
2. **OpenCV webcam region auto-detection** (face detection + consensus)
3. **OpenCV layout change detection** (for multi-scene videos)
4. Silence detection + cut planner
5. Basic state-based zooms (instant snaps between desktop-visible / reaction / mixed states)
6. Desktop reference trigger word detection (applies zoom cap)
7. RMS-driven zoom level selection (intensity affects which zoom level)
8. Spike punch-ins (instant snap to tighter zoom)
9. FFmpeg exporter using **crop+scale** (fast, no zoompan)
10. **Free tier limits:** 3 exports/month, max 10 min per export
11. Export tracking in backend

**Success =** Consistent long-form output that "feels edited" with tight cuts and punchy instant zooms. Webcam region auto-detected so users don't manually configure. **Fast exports** (10-20 min for 1-hour video). Free users can try it, paid users get unlimited.

### Phase 3 — Polish + Tuning

* tuning knobs
* presets ("Calm", "Normal", "Chaotic Chat", "Roast Mode")
* reliability and diagnostics
* performance and cost controls

---

## 7) Success Criteria (Only What Matters)

### Live Chat

* Reacts correctly to mic speech changes (especially spikes)
* Reacts coherently to desktop transcript content
* **Remembers the whole session** — can reference things from 20+ minutes ago
* Uses provided transcript to tease upcoming events and callback to past moments
* Pacing feels human: bursts during hype, quiet during dead air
* Reactor can "play with chat" to drive engagement
* Low perceived latency (first line quickly after a trigger)
* Transcript sync tracks pause/rewind/skip without manual intervention

### Auto-Editor

* Cuts remove dead air without clipping speech
* Zooms are plentiful but not nauseating
* Desktop visibility constraint respected
* Output is deterministic and reproducible
* No API calls inside the editor

---

## 8) Future Considerations (Post-V1)

These are explicitly **out of scope for V1** but worth documenting for future planning.

**Note:** Features marked with 💰 are planned as **Pro tier and above only**.

### 8.1 Overlay Customization
* Multiple chat themes (Twitch-style, YouTube-style, custom)
* User-uploadable emote packs
* Font/color customization
* Animated entry effects for chat lines

### 8.2 💰 AI Shorts Generation (Pro+)
* Detect "highlight moments" from spikes + chat activity
* Auto-generate vertical shorts with captions
* Thumbnail generation

### 8.3 Advanced Audio Understanding
* Audio event detection (laughs, screams, music swells)
* Speaker diarization for multi-person content
* Audio fingerprinting for more accurate transcript sync

### 8.4 Memory Across Sessions
* Persistent "viewer" personalities
* Cross-session callbacks ("remember last week when...")
* Viewer relationship simulation

### 8.5 Multi-language Support
* Non-English transcript handling
* Translated chat generation

### 8.6 💰 AI Content Generation (Pro+)
* AI title generation
* AI thumbnail generation  
* AI metadata/tags generation
* SEO optimization suggestions

### 8.7 💰 Analytics & Insights (Pro+)
* Engagement prediction from chat patterns
* Session reports (best moments, chat activity graphs)
* A/B test different chat styles
* Performance comparisons over time

**Rule:** None of these ship until V1 Live Chat + Editor both feel excellent.

---

## Final Statement

We are building a disciplined V1 base:

* **Live Chat:** Subscription-based access (no user API keys), LLM calls proxied through our backend (OpenRouter on our end), faster-whisper transcription, optional user-pasted transcript with auto-sync, checkpoint summaries + running facts for session-long memory, versioned prompts, **Tauri desktop app** with transparent overlay + control panel. **Chat should feel like real humans who've been watching the whole time.**

* **Auto Editor:** Deterministic long-only, cuts + instant zoom snaps via crop+scale (fast exports), desktop trigger word detection, no AI calls, reproducible outputs. **Free tier with limits** (3 exports/month, 10 min max), unlimited for paid subscribers.

* **Business Model:** Subscription tiers (Free → Starter → Pro → Unlimited) with hour caps for live chat. Future AI features (shorts, titles, thumbnails) gated to Pro+.

Nothing else ships until these two feel excellent.