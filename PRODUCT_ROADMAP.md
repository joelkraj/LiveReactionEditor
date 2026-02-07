# LiveReactionEditor — Product Roadmap & Discussion

*Last updated: Feb 6, 2026*

---

## Current State: Editor Engine MVP ✓

### What's Working
- Context classification: desktop audio loud = desktop moment, quiet = webcam moment
- Silence detection: mic quiet + webcam context only = cuttable (min 1.5s default)
- Progressive zoom: speech duration drives stepped zoom (0.5s→1.5x, 2s→2.0x, 4s→max)
- Emergent randomness from hysteresis/carry-over — DESIRED, DO NOT CHANGE
- Desktop moments: NO edits at all. Webcam moments: silence cuts + zooms
- Zoom speeds: smooth (0.5s), medium (0.35s), snappy (0.25s), instant (0.03s)

### Existing AI Infrastructure
- **faster-whisper** (`core/whisper/streaming.py`): Real-time streaming transcription, GPU/CPU auto-fallback, VAD filtering, mic+desktop source support
- **OpenRouter API client** (`core/chat/api_client.py`): Gemini 2.5 Flash Lite primary, fallback to GPT-4o-mini/DeepSeek, streaming SSE, retry/backoff
- **Chat generator** (`core/chat/generator.py`): Prompt templates, dedup buffer, burst generation, checkpoint summaries, running fact extraction
- **Prompt system** (`core/chat/prompts.py`): Template-based with {variable} substitution, loaded from disk or defaults

---

## Product Tiers

| Tier | Features | Model |
|------|----------|-------|
| **Free** | Long-form editor (analyze + export) | Free forever |
| **Paid** | Live chat overlay + shorts editor | Usage-based subscription |
| **Upsell** | Live chat add-on OR shorts add-on | À la carte |

---

## Part 1: Long-Form Editor — Non-AI Improvements

### 1.1 RMS-Weighted Zoom Progression
**Impact: HIGH | Effort: LOW**

Currently speech is binary (on/off via hysteresis). The mic RMS has huge dynamic range (avg 0.007, max 0.104). Louder/more energetic speech should accelerate zoom progression. Calm speaking = slower ramp, excited yelling = faster ramp. This improves speech-sync feel without touching the core stepped logic or the emergent randomness (which comes from hysteresis timing, not scale calculation).

### 1.2 Zoom Scale Granularity
**Impact: MEDIUM | Effort: LOW**

Currently 3 steps: 1.5x → 2.0x → max. Adding intermediate steps (e.g. 1.2x, 1.5x, 1.8x, 2.0x, 2.3x, max) with tighter duration thresholds creates more organic-feeling progression. Combined with RMS weighting, the ramp feels smooth but is still stepped internally.

### 1.3 Audio Crossfades at Silence Cuts
**Impact: HIGH | Effort: LOW**

When silence is cut, there's currently a hard edit. A 50-100ms audio crossfade at each cut point eliminates pops/clicks and makes silence removal feel invisible. Small exporter change, big quality impact.

### 1.4 J-Cuts at Context Transitions
**Impact: MEDIUM | Effort: MEDIUM**

When transitioning desktop → webcam (user pauses video, starts talking), leading the audio ~0.2s before the visual zoom kicks in creates a professional broadcast feel. The viewer hears the creator start speaking before the zoom engages.

### 1.5 Mic Noise Floor Auto-Calibration
**Impact: HIGH | Effort: MEDIUM**

Fixed -40dB speech threshold doesn't work across all setups. Auto-detect noise floor from the quietest 10th percentile of the mic track, then set speech/silence thresholds relative to that baseline. Makes analysis reliable without the user touching sliders. "It just works" across any mic, room, or gain setting.

### 1.6 Energy Burst Detection (Laughter/Gasps/Exclamations)
**Impact: MEDIUM | Effort: MEDIUM**

Short loud bursts (>2x average RMS, <0.5s duration) aren't sustained speech but are high-energy reaction moments. A secondary detector could trigger a quick zoom punch for emphasis. Catches genuine reaction moments that the speech tracker misses because they're too brief to accumulate continuous_speech.

---

## Part 2: Long-Form Editor — AI Enhancements

### 2.1 Whisper-Based Speech Detection (Replaces RMS)
**Impact: VERY HIGH | Effort: MEDIUM**

Currently speech detection is RMS + hysteresis at -40dB. This is fragile — different mics, rooms, and gain settings produce wildly different RMS baselines. Whisper provides **word-level timestamps** that are ground truth for speech activity regardless of recording conditions.

Pipeline:
1. Run faster-whisper on the mic track in offline/full-file mode (not streaming chunks)
2. Extract word-level timestamps → binary speech activity timeline
3. Feed into the existing zoom engine as a replacement for RMS-based `speech_active`
4. Keep RMS data as a secondary signal for energy weighting

Benefits:
- No threshold tuning needed — whisper knows what speech is
- Reliable across any mic/room/gain setup
- Transcript is a free byproduct (reusable for captions, shorts, emphasis detection)
- Language detection comes free

### 2.2 Auto-Captioning (Whisper → Animated Captions)
**Impact: VERY HIGH | Effort: MEDIUM-HIGH**

Whisper word-level timestamps → animated word-by-word captions burned into export. This is the single highest-engagement feature for any video content right now. Every creator expects it. The whisper pass from 2.1 provides this data for free — just need a caption renderer in the exporter (ffmpeg drawtext or ASS subtitle overlay).

Styling options:
- Word-by-word highlight (CapCut style)
- Full sentence with active word bold
- Configurable font, color, size, position, background
- Optional: only during webcam moments (no captions over desktop content)

### 2.3 Reaction Intensity Scoring
**Impact: HIGH | Effort: MEDIUM**

Combine multiple signals into a per-frame "reaction intensity" score:
- Mic RMS energy (how loud)
- Speech rate from whisper (words per second — faster = more excited)
- Whisper confidence (clear speech vs. mumbling/laughing)
- Energy delta: mic spike relative to recent baseline

This score can drive zoom behavior more naturally than pure speech duration. High intensity = aggressive zoom, low intensity = gentle zoom. The existing stepped system stays, but the *speed* of progression through steps varies with intensity.

### 2.4 LLM Emphasis/Emotion Tagging
**Impact: MEDIUM | Effort: MEDIUM**

Feed whisper transcript chunks to Gemini Flash Lite:
```
Tag each phrase by emotional intensity for a reaction video:
- excited / surprised / angry / calm / laughing / confused
[00:45] "WAIT WHAT no way dude"
[00:48] "okay so basically what happened was..."
```

Map tags to zoom behavior:
- "excited" / "surprised" → faster zoom ramp, hold at higher scale
- "calm" → slower ramp, lower target scale
- "laughing" → quick zoom punch (burst detection)

Cost: ~$0.003 per 10-min video via Gemini Flash Lite. Negligible.

### 2.5 Content-Aware Silence Preservation
**Impact: LOW-MEDIUM | Effort: LOW**

Some silences are intentional — dramatic pauses, thinking moments, building suspense before a take. Feed the transcript context around a silence region to the LLM:
```
The creator said "no... no way..." then went silent for 3 seconds, 
then said "I CALLED IT". Is this silence dramatic or dead air?
```

If dramatic/intentional → don't cut it. Lightweight API call, prevents the worst kind of bad edit where a dramatic beat gets removed.

### 2.6 Desktop Content Awareness
**Impact: MEDIUM | Effort: MEDIUM**

Whisper the desktop track to understand WHAT the creator is watching. This enables:
- Knowing when something shocking/funny happens in the source video (energy spike in desktop audio + specific words)
- Correlating desktop events with creator reactions for better moment scoring
- Preserving context: don't cut silence right before a big moment in the source video

This data feeds into both long-form quality (smarter editing decisions) and shorts generation (identifying the best reaction setups).

---

## Part 3: Shorts Editor — Reaction-Specific

### 3.1 Core Philosophy: Reaction Shorts Are NOT Generic Viral Clips

A viral reaction short has a specific three-part structure that generic "find the loudest moment" approaches miss entirely:

1. **SETUP** — What's happening in the video they're watching (gives the viewer context)
2. **THE MOMENT** — Something unexpected/funny/shocking happens in the source content
3. **THE REACTION** — The creator's genuine, unfiltered response

**All three are required.** A reaction without context is confusing. Context without a reaction is just a re-upload. The AI must find moments where all three align.

### 3.2 What Makes a Reaction Short Go Viral

Based on what performs on YouTube Shorts, TikTok, and clips:

- **Genuine surprise** — Creator didn't see it coming, authentic "WHAT?!" moment
- **Strong disagreement** — Creator pushes back hard on something in the video
- **Relatability** — Creator says exactly what the viewer is thinking
- **Comedy** — Creator's reaction is funnier than the source content itself
- **Context payoff** — Brief setup → big reaction (the shorter the setup, the better)
- **Emotional extremes** — Laughter, shock, anger, hype — NOT mild interest

What does NOT work:
- Long stretches of calm commentary
- Creator silently watching
- Reactions that need 2+ minutes of context to understand
- Generic "that's crazy" responses with no energy

### 3.3 AI Highlight Detection Pipeline

This pipeline is specifically designed for reaction content, not generic highlights.

**Step 1: Dual-Track Transcription**
Run faster-whisper on BOTH tracks separately:
- **Mic transcript** with word timestamps → what the creator is saying
- **Desktop transcript** with word timestamps → what's happening in the source video

This gives us the full picture of the interaction between creator and content.

**Step 2: Energy Timeline**
Already have this from the editor engine:
- Mic RMS per frame (creator energy)
- Desktop RMS per frame (source content energy)
- Context classification (webcam vs desktop)

**Step 3: Reaction Event Detection**
Find moments where these signals converge:

```
REACTION EVENT = {
    desktop_event:  energy spike OR notable words in desktop transcript
    followed_by:    context switch (desktop → webcam) within 2 seconds
    reaction:       mic energy spike + high speech rate + emotional words
    intensity:      mic_energy_delta × speech_rate × emotion_score
}
```

The KEY metric is the **energy delta** — the difference between the creator's baseline energy and their peak during the reaction. A creator who goes from calm to screaming is a better clip than one who's been loud the whole time.

**Step 4: LLM Scoring & Clip Boundary Selection**

Feed detected reaction events + transcripts to the LLM:

```
You are analyzing a reaction video to find the best moments for 
YouTube Shorts (30-60 seconds). This creator reacts to online videos.

For each candidate moment, evaluate:
1. SETUP QUALITY: Is there enough context for a viewer who hasn't 
   seen the source video to understand what's happening? (1-10)
2. REACTION AUTHENTICITY: Does the reaction feel genuine and 
   unscripted? (1-10) 
3. STANDALONE VALUE: Would this clip make sense and be entertaining 
   without any other context? (1-10)
4. HOOK POTENTIAL: Is there a moment in the first 2 seconds that 
   would stop someone from scrolling? (1-10)

For each moment, suggest:
- clip_start: Include enough setup for context (usually 5-15s before reaction)
- clip_end: End shortly after the peak reaction (don't let it trail off)
- hook_start: The exact second to START the short (often the reaction itself,
  then cut to setup, then replay the reaction — or just linear if setup is short)

TRANSCRIPT DATA:
[Desktop audio] [00:30-00:45] "...and then he actually jumped off the..."
[Creator mic]   [00:45-00:48] *silence, watching*
[Creator mic]   [00:48-00:52] "NO WAY. NO. WHAT?! Chat, did you see that?!"
Energy: desktop avg 0.08, creator spike to 0.15 at 00:48
...
```

**Step 5: Clip Assembly**
For each scored moment:
1. Extract the clip boundaries
2. Apply vertical reframing (see 3.4)
3. Add auto-captions (from whisper data, already available)
4. Optional: hook optimization (reorder first 2 seconds for max retention)

### 3.4 Vertical Reframing (9:16)

Layout selection should be automatic based on the moment's context:

| Layout | When | Detection |
|--------|------|-----------|
| **Split screen** (source top 50%, face bottom 50%) | Default for reaction shorts — shows both content and reaction | Always use unless pure webcam |
| **Face-dominant** (face 70%, tiny PiP of source) | Pure commentary moments, no source content needed | webcam context + high speech + low desktop relevance |
| **Source-dominant** (source 70%, face PiP corner) | The source content IS the star, reaction is secondary | LLM says setup quality > reaction quality |

For reaction content, **split screen is almost always correct**. The viewer needs to see BOTH what's happening and the creator's face. Face-dominant only works for pure commentary/rant moments.

### 3.5 Multi-Short Generation

Analyze one video → generate 3-5 ranked short candidates:

```
┌─────────────────────────────────────────────┐
│  Shorts Generated from "Reacting to..."     │
│                                              │
│  ⭐ #1 "NO WAY moment" (0:48-1:32)          │
│     Score: 9.2 | Category: Shocked           │
│     [Preview] [Edit] [Export]                │
│                                              │
│  #2 "I called it" (3:15-3:58)               │
│     Score: 7.8 | Category: Vindicated        │
│     [Preview] [Edit] [Export]                │
│                                              │
│  #3 "Chat was right" (5:22-5:55)            │
│     Score: 6.5 | Category: Funny             │
│     [Preview] [Edit] [Export]                │
│                                              │
│  [Generate More] [Re-analyze]                │
└─────────────────────────────────────────────┘
```

User can:
- Preview each candidate
- Adjust clip boundaries (trim start/end)
- Pick caption style
- Export selected shorts
- Regenerate if none are good

### 3.6 Streamer-Specific: Reacting to Chat

When a streamer is reading/reacting to chat messages (not a video):

- No desktop audio track to analyze — detection shifts to mic-only
- **Chat log integration** (if available): velocity spikes, emote frequency, donation/sub alerts as highlight markers
- **Mic energy patterns**: Reading chat → calm voice. Reacting to chat → energy spike. The delta between reading and reacting IS the clip moment.
- **Whisper transcript analysis**: Detect when creator reads a chat message aloud (often prefaced with "chat says..." or a username) followed by their reaction

Structure for chat-reaction shorts:
1. Creator reads the chat message (setup)
2. Creator reacts (payoff)
3. Optionally overlay the chat message as text on screen

---

## Part 4: AI Cost Analysis

| Operation | Method | Cost per 10-min video |
|-----------|--------|----------------------|
| Whisper transcription (mic) | Local GPU | $0 (compute time ~30s) |
| Whisper transcription (desktop) | Local GPU | $0 (compute time ~30s) |
| LLM highlight scoring | Gemini Flash Lite | ~$0.005 |
| LLM emphasis tagging | Gemini Flash Lite | ~$0.003 |
| LLM silence preservation check | Gemini Flash Lite | ~$0.001 |
| **Total AI cost per video** | | **< $0.01** |

For shorts generation (more LLM calls for scoring + boundary selection):
| Operation | Cost per video |
|-----------|---------------|
| Whisper (already done from editor) | $0 |
| LLM moment scoring (3-5 candidates) | ~$0.01 |
| LLM clip boundary optimization | ~$0.005 |
| **Total shorts cost per video** | **< $0.02** |

AI costs are negligible. The real cost is compute time for whisper + ffmpeg rendering.

---

## Part 5: Priority Roadmap

### Phase 1: Long-Form Polish (Free Tier Quality)
*Goal: Make free editor reliably produce good edits on any setup*

1. Audio crossfades at silence cuts
2. Mic noise floor auto-calibration
3. RMS-weighted zoom progression
4. Zoom scale granularity (more steps)
5. Energy burst detection (laughter/gasps)

### Phase 2: AI Foundation (Enables Both Paid Features)
*Goal: Build the whisper + LLM infrastructure that shorts and captions both need*

6. Offline whisper transcription for editor (full-file mode, both tracks)
7. Whisper-based speech detection (replaces RMS thresholding)
8. Auto-captioning engine (word-level timestamps → styled text overlay)
9. Reaction intensity scoring (combined signal)

### Phase 3: Shorts Editor (Paid Tier — Reaction-Specific)
*Goal: Automatically find and package the best reaction moments as vertical shorts*

10. Reaction event detection (dual-track analysis)
11. LLM highlight scoring with reaction-specific prompting
12. Vertical reframer (split-screen, face-dominant, source-dominant)
13. Multi-short generation UI (ranked candidates, preview, adjust, export)
14. Hook optimization (attention-grabbing first 2 seconds)

### Phase 4: Advanced Polish
*Goal: Professional-grade output quality*

15. LLM emphasis/emotion tagging → zoom behavior
16. J-cuts at context transitions
17. Content-aware silence preservation
18. Desktop content awareness (understand source video)
19. Chat log integration for streamer clips

---

## Part 6: Live Chat System — Authenticity & Engagement Improvements

### 6.1 Current System Architecture

```
Audio Capture (mic + desktop)
    → RingBuffer → AudioDetector (RMS, spikes, activity levels)
    → RingBuffer → WhisperTranscriber (streaming, mic + desktop)
                       → TranscriptWindow (rolling 3-min context)
                       → TranscriptSync (fuzzy-match to YouTube transcript)
                       → CheckpointManager (5-min LLM summaries)
                       → RunningFacts (characters, jokes, predictions)

PacingEngine (2-14 BPM, frequency/energy/burst sliders)
    → ChatGenerator (LLM prompt → parsed messages)
        → DedupeBuffer (fuzzy matching, rapidfuzz)
        → WebSocket Server → OBS Browser Source overlay
```

Existing modules:
- `core/audio/` — capture, detector, ringbuffer, pipeline
- `core/whisper/` — streaming transcription, GPU/CPU fallback
- `core/context/` — transcript_window, transcript_sync, checkpoints, running_facts, youtube
- `core/chat/` — api_client (OpenRouter), generator, pacing, dedupe, prompts
- `core/server/` — websocket, http
- `main_live.py` — orchestrator

Chat style sliders (live-tunable via WebSocket):
- frequency, energy, roast_level, questions, confusion, spam_bursts, callbacks

### 6.2 What Makes Real Twitch Chat Feel Real (Current Gaps)

**Problem 1: Batch delivery feels robotic**
Currently all messages from a generation arrive simultaneously via `_generate_chat()`. Real chat has messages trickling in over 0.5-3 seconds as different "viewers" type at different speeds. A batch of 5 messages arriving in the same frame screams "AI generated."

**Problem 2: No persistent viewer identities**
Username is picked randomly per message (`random.choice(self._usernames)`). Real chat has regulars — "NoobMaster69" who always has hot takes, "LurkingLegend" who only types during big moments, "EmoteSpammer" who sends mostly emotes. Without persistence, there's no sense of community.

**Problem 3: Text-heavy, emote-light**
Real Twitch chat is 30-50% emotes. Current LLM output is almost entirely text. Missing: pure emote messages ("KEKW"), emote combos ("PogChamp PogChamp PogChamp"), text+emote ("bro what LMAO 💀"). The LLM naturally writes full sentences — real chatters don't.

**Problem 4: No reaction timing curve**
After a big moment, real chat doesn't arrive in a flat batch. It follows a wave: first reactor at 0.3s (fast typer), peak at 1-2s, trailing messages at 3-5s. The current pacing engine controls WHEN to generate but not the delivery shape.

**Problem 5: No inter-message awareness**
Messages are generated independently. Real chatters respond to each other: "@user you're tripping", "^^^ THIS", "no cap" (agreeing with previous message), arguments between chatters. The dedup buffer tracks recent messages but the LLM doesn't generate responses TO them.

**Problem 6: Dedup prevents natural spam**
During hype moments, real chat has near-identical messages flooding in: "LETS GOOO", "W", "KEKW KEKW KEKW". The 80% fuzzy similarity threshold in DedupeBuffer actively prevents this. Spam should be ALLOWED during hype, not blocked.

**Problem 7: Dead silence during low activity**
When the pacing engine slows down during silent moments, chat goes dead. Real chat never fully dies — there are lurkers emerging, off-topic messages, "!lurk", late reactions to earlier moments, random emotes.

**Problem 8: Messages are too clean**
LLM output has perfect grammar, punctuation, and spelling. Real chat has typos ("thet was insane"), weird caps ("BROOOO"), no punctuation ("bro what no way"), abbreviations ("ngl that was crazy").

### 6.3 Proposed Improvements

#### 6.3.1 Persistent Viewer Personas
**Impact: VERY HIGH | Effort: MEDIUM**

Create 15-25 virtual "viewers" with persistent identities:

```python
@dataclass
class ViewerPersona:
    username: str
    color: str
    personality: str          # "hype", "analytical", "troll", "lurker", "emote_spammer"
    typing_speed: float       # 0.0-1.0 (0=slow, 1=instant)
    activity_threshold: float # 0.0-1.0 (how hype does the moment need to be for them to type)
    emote_ratio: float        # 0.0-1.0 (chance of sending emote-only message)
    avg_message_length: str   # "short", "medium", "long"
    catchphrase: str          # Optional recurring phrase ("called it", "here we go", etc.)
    last_active: float        # Timestamp of last message (for cooldown)
    session_message_count: int
```

Behavior:
- "Lurker" personas only speak during HIGH/HYPE activity (big reactions)
- "Hype" personas type on almost every generation cycle
- "Analytical" personas write slightly longer, more thoughtful messages
- "Troll" personas disagree or have bad takes
- "Emote spammer" sends 80%+ emote-only messages
- Each persona has a cooldown to avoid one person dominating chat

The LLM prompt includes which persona is "speaking" so it can match their voice. The persona pool stays consistent for the entire session, creating a sense of community.

#### 6.3.2 Staggered Message Delivery
**Impact: HIGH | Effort: LOW**

Instead of broadcasting all messages from a batch simultaneously, add per-message delays based on the persona's `typing_speed`:

```python
async def _deliver_messages(self, messages: List[ChatMessage]):
    for msg in messages:
        persona = self._get_persona(msg.username)
        # Fast typer: 0.1-0.3s, slow typer: 1.0-2.5s
        delay = lerp(2.5, 0.1, persona.typing_speed)
        delay *= random.uniform(0.7, 1.3)  # Jitter
        await asyncio.sleep(delay)
        await self.server.send_chat(msg.username, msg.text, msg.color)
```

This single change makes chat feel dramatically more real. Messages trickle in rather than appearing as a block.

#### 6.3.3 Reaction Wave Pattern
**Impact: HIGH | Effort: MEDIUM**

After a spike event (big moment detected), trigger a "wave" instead of a batch:

```
Time after moment:
  0.0-0.3s  → 1 message (fastest typer, usually emote-only: "WHAT")
  0.3-1.0s  → 2-3 messages (fast typers, short reactions: "NO WAY", "BRO")
  1.0-2.0s  → 3-5 messages (normal typers, full reactions)
  2.0-4.0s  → 1-2 messages (slow typers, late arrivals, longer takes)
  4.0-8.0s  → 0-1 messages (the person who always comments late)
```

Each wave phase generates separately with a different prompt context ("you're reacting immediately" vs "you saw this 5 seconds ago"). This creates the natural chat velocity curve.

#### 6.3.4 Emote System
**Impact: HIGH | Effort: MEDIUM**

Dedicated emote vocabulary mapped to contexts:

```python
EMOTE_MAP = {
    "funny":    ["KEKW", "LMAO", "😂", "💀", "OMEGALUL", "LUL"],
    "shocked":  ["PogChamp", "Pog", "WHAT", "😱", "monkaW"],
    "scary":    ["monkaS", "monkaW", "👀", "😨"],
    "sad":      ["Sadge", "PepeHands", "😢", "FeelsBadMan"],
    "hype":     ["LETS GO", "PogChamp", "🔥", "W", "BASED"],
    "agree":    ["TRUE", "BASED", "real", "no cap", "fr fr"],
    "disagree": ["CAP", "nah", "bad take", "L", "ratio"],
    "idle":     ["👀", "monkaS", "...", "🤔", "FeelsOkayMan"],
}
```

Message types should follow a distribution:
- 30% emote-only messages (pure emotes, 1-3 emotes)
- 40% text messages (short, Twitch-style)
- 20% text + emote combo ("bro that was insane KEKW")
- 10% longer messages (hot takes, questions, callbacks)

The LLM doesn't need to generate emote messages — those can be picked mechanically based on the current activity context and persona's emote_ratio. Only the text messages need LLM generation.

#### 6.3.5 Hype Spam System (Override Dedup During Bursts)
**Impact: MEDIUM | Effort: LOW**

During HYPE activity, temporarily disable or loosen the dedup threshold. Allow near-identical messages because that's what real hype looks like:

```python
# In DedupeBuffer
def is_duplicate(self, line: ChatLine, allow_spam: bool = False) -> bool:
    if allow_spam:
        # During hype, only block exact duplicates from same username
        return any(
            existing.message.lower() == line.message.lower() and
            existing.username == line.username
            for existing in self._buffer
        )
    # Normal dedup logic...
```

Hype spam messages can be generated mechanically (no LLM needed):
- Pick 1-2 messages from `["LETS GOOO", "W", "WWWW", "NO WAY", "PogChamp PogChamp PogChamp"]`
- Repeat them 3-5 times with different usernames
- Deliver in rapid succession (0.1-0.3s spacing)

#### 6.3.6 Idle/Lurker Chat
**Impact: MEDIUM | Effort: LOW**

During SILENT/LOW activity, instead of just slowing the interval, generate different types of messages:

```python
IDLE_MESSAGES = [
    # Lurker emergence
    "just got here, what did I miss",
    "!lurk",
    "first time watching this channel",
    # Off-topic
    "chat what should I eat",
    "anyone else watching at 3am",
    # Emotes
    "👀",
    "FeelsOkayMan",
    "monkaS",
    # Late reactions (reference recent context)
    # These would need transcript context
]
```

Some idle messages can be mechanical (no LLM). Others (late reactions referencing earlier content) use the LLM with a modified prompt: "You're a chatter who just tuned in or is responding to something from a minute ago."

#### 6.3.7 Inter-Message Threading
**Impact: MEDIUM | Effort: MEDIUM**

Include 2-3 recent chat messages in the LLM prompt and explicitly instruct it to sometimes respond to them:

```
RECENT CHAT:
NoobMaster69: that was definitely staged
ChillVibes_: nah bro its real

Generate 1-3 messages. You MAY respond to a recent message (e.g. agree, 
disagree, or reference it). Use @username or "^^^ this" format when responding.
```

This creates the illusion of chatters having conversations, which is the strongest authenticity signal.

#### 6.3.8 Imperfect Text Generation
**Impact: MEDIUM | Effort: LOW**

Post-process LLM output to add human imperfections:

```python
def humanize_message(text: str, persona: ViewerPersona) -> str:
    # Random chance to lowercase everything
    if random.random() < 0.3:
        text = text.lower()
    # Random chance to ALL CAPS
    if random.random() < 0.1:
        text = text.upper()
    # Remove ending punctuation (real chatters don't use periods)
    text = text.rstrip('.')
    # Random chance for typo (swap two adjacent chars)
    if random.random() < 0.1 and len(text) > 5:
        i = random.randint(1, len(text) - 2)
        text = text[:i] + text[i+1] + text[i] + text[i+2:]
    return text
```

Small change, but perfectly-punctuated messages are the #1 tell for AI chat.

#### 6.3.9 Foreshadowing (YouTube Transcript Sync)
**Impact: HIGH | Effort: MEDIUM**

The `TranscriptSync` module already fuzzy-matches whisper output to a provided YouTube transcript and tracks position. This means the system KNOWS what's coming in the video before the creator sees it.

Use this for foreshadowing messages from "chatters who've seen the video":

```
Current position: 2:30 in video
Upcoming transcript at 2:45: "...and then he reveals he was the killer all along..."

Generate a chat message from someone who's seen this video before.
They should hint WITHOUT spoiling. Examples:
- "wait for it..."
- "oh he's not ready for this"
- "chat don't spoil it"
- "bro just wait 💀"
```

Timing: Only trigger these when a "big moment" is approaching (detectable from the YouTube transcript or energy timeline). Maybe 10-15 seconds before the moment.

This is HUGE for reaction content authenticity. Real reaction streams always have viewers who've already seen the content dropping hints.

#### 6.3.10 Energy-Matched Chat Tone
**Impact: MEDIUM | Effort: LOW**

The current pacing engine adjusts FREQUENCY based on activity, but not TONE. Chat should match the creator's energy:

| Creator state | Chat behavior |
|---------------|---------------|
| Whispering/tense | Quiet emotes: "👀", "monkaS", short messages |
| Normal talking | Regular chat mix |
| Excited/loud | ALL CAPS, spam, rapid fire, hype emotes |
| Laughing | "LMAOOO", "💀💀💀", "IM DEAD", laughing emotes |
| Angry/frustrated | "TRUEE", "W TAKE", or trolling: "it's not that deep bro" |
| Silent (watching) | Minimal chat, occasional "👀", context about what's happening |

Map the mic RMS and whisper emotion (if available) to a tone parameter that influences both prompt and mechanical message selection.

#### 6.3.11 Sub/Donation/Event Simulation
**Impact: MEDIUM | Effort: MEDIUM**

Periodic system messages that break up the chat flow:

```python
EVENT_TYPES = [
    {"type": "sub", "template": "🎉 {username} just subscribed!"},
    {"type": "resub", "template": "🎉 {username} subscribed for {months} months!"},
    {"type": "gift", "template": "🎁 {username} gifted {count} subs!"},
    {"type": "bits", "template": "💎 {username} cheered {amount} bits!"},
    {"type": "raid", "template": "🚀 {username} is raiding with {count} viewers!"},
]
```

Frequency: 1 event every 3-10 minutes (configurable). Events should correlate slightly with hype moments — subs/bits tend to come during exciting parts of real streams.

These create natural breaks in the chat flow and add to the "this is a real stream" feeling in the final video.

#### 6.3.12 Viewer Count Simulation
**Impact: LOW-MEDIUM | Effort: LOW**

A simulated viewer count that fluctuates naturally:

```python
class ViewerCountSimulator:
    def __init__(self, base_count: int = 150):
        self.base = base_count
        self.current = base_count
    
    def tick(self, activity_level: float) -> int:
        # Drift toward base + activity bonus
        target = self.base + int(activity_level * self.base * 0.3)
        self.current += random.randint(-2, 3)  # Small jitter
        self.current = int(lerp(self.current, target, 0.05))  # Slow drift
        return max(1, self.current)
```

Displayed in the overlay. Grows slowly during the session, spikes slightly during hype moments. Adds to the "live stream" feel.

### 6.4 Chat Data as Editor Signal

**This is where live chat and the editor connect.**

The chat system generates a session log (`session_log.txt`) with timestamped messages. This data can feed back into the editor:

1. **Chat velocity as engagement signal** — Moments where chat is moving fastest = most engaging content. The editor can use this as an additional signal alongside RMS energy for:
   - Zoom intensity (faster chat = more zoom)
   - Shorts highlight scoring (chat velocity spike = good clip candidate)
   - Silence preservation (don't cut silence right before a chat velocity spike)

2. **Chat-synced highlights for shorts** — When generating shorts, moments with the highest chat velocity + creator energy are the best candidates. Chat velocity is a crowd-sourced engagement metric, even if the crowd is simulated.

3. **Chat overlay in exported video** — The editor can burn the simulated chat into the final video as an overlay, matching the chat messages to their timestamps. This makes the final YouTube upload look like it had a real live audience.

### 6.5 Prompt Engineering for Reaction Content

The current prompt template is generic Twitch chat. For reaction streamers specifically, the prompt should emphasize:

```
You are generating Twitch chat for a REACTION streamer who is watching online content.

CRITICAL RULES:
- React to BOTH the video content AND the creator's reaction to it
- "his face when he saw that 💀" (reacting to the reaction)
- "chat he doesn't know what's coming" (foreshadowing)
- "I TOLD YOU" (callback to earlier prediction)
- Keep messages SHORT. Real chat is 3-15 words max.
- 30% of messages should be emote-only or emote-heavy
- Disagree sometimes. Not every message should agree with the creator.
- Reference the VIDEO content, not just the creator.

BAD (too generic): "Wow that's crazy!"
GOOD (reaction-specific): "bro his jaw DROPPED 💀"
BAD (too long): "I can't believe that just happened, that was so unexpected"
GOOD (Twitch-length): "NO SHOT"
```

---

## Part 7: Product Vision Summary

### What We're Building
A complete toolkit for reaction streamers with no/slow chats:
1. **Live Chat** — AI-simulated Twitch chat that feels real, reactive, and engaging
2. **Long-Form Editor** — Automated editing of reaction videos (silence cuts + zoom)
3. **Shorts Editor** — AI-powered clip finder specifically for reaction content

### How They Connect
```
LIVE SESSION                          POST-SESSION
┌─────────────────────┐     ┌────────────────────────────────┐
│ Audio Capture        │     │                                │
│   → Whisper          │     │  Long-Form Editor              │
│   → Chat Generator   │────▶│    → Silence cuts (webcam only)│
│   → Session Log      │     │    → Progressive zoom          │
│   → Overlay (OBS)    │     │    → Auto-captions (whisper)   │
│                      │     │    → Chat overlay (from log)   │
│                      │     │                                │
│                      │     │  Shorts Editor                 │
│                      │     │    → Highlight detection (AI)  │
│                      │     │    → Vertical reframing        │
│                      │     │    → Auto-captions             │
│                      │     │    → Chat velocity signals     │
└─────────────────────┘     └────────────────────────────────┘
```

The live chat session produces data (transcripts, chat log, session metrics) that the editors consume. The editors don't need the live chat to function (they can analyze raw video), but the live chat data makes them BETTER — chat velocity as an engagement signal, session transcript as pre-computed whisper data, etc.

---

## Part 8: Updated Priority Roadmap

### Phase 1: Long-Form Polish (Free Tier Quality)
*Goal: Make free editor reliably produce good edits on any setup*

1. Audio crossfades at silence cuts
2. Mic noise floor auto-calibration
3. RMS-weighted zoom progression
4. Zoom scale granularity (more steps)
5. Energy burst detection (laughter/gasps)

### Phase 2: Live Chat Authenticity (Paid Tier — Core Value)
*Goal: Make simulated chat indistinguishable from small real chat*

6. Persistent viewer personas (15-25 identities with distinct behaviors)
7. Staggered message delivery (per-persona typing speed delays)
8. Emote system (contextual emotes, emote-only messages, emote ratios)
9. Reaction wave pattern (timed delivery curve after big moments)
10. Hype spam system (override dedup during bursts)
11. Imperfect text post-processing (lowercase, caps, typos, no periods)
12. Idle/lurker chat (off-topic, late reactions, lurker emergence)
13. Inter-message threading (chatters responding to each other)
14. Reaction-specific prompt engineering

### Phase 3: AI Foundation (Enables Shorts + Captions)
*Goal: Build the whisper + LLM infrastructure that shorts and captions both need*

15. Offline whisper transcription for editor (full-file mode, both tracks)
16. Whisper-based speech detection (replaces RMS thresholding)
17. Auto-captioning engine (word-level timestamps → styled text overlay)
18. Reaction intensity scoring (combined signal)

### Phase 4: Live Chat Advanced (Paid Tier — Differentiation)
*Goal: Features that make the chat feel like a real community*

19. Energy-matched chat tone (whisper→quiet chat, yelling→hype chat)
20. Foreshadowing via YouTube transcript sync (hint at upcoming moments)
21. Sub/donation/event simulation
22. Viewer count simulation
23. Chat velocity → editor signal pipeline
24. Chat overlay in exported video

### Phase 5: Shorts Editor (Paid Tier — Reaction-Specific)
*Goal: Automatically find and package the best reaction moments as vertical shorts*

25. Reaction event detection (dual-track analysis)
26. LLM highlight scoring with reaction-specific prompting
27. Vertical reframer (split-screen, face-dominant, source-dominant)
28. Multi-short generation UI (ranked candidates, preview, adjust, export)
29. Hook optimization (attention-grabbing first 2 seconds)

### Phase 6: Advanced Polish
*Goal: Professional-grade output quality*

30. LLM emphasis/emotion tagging → zoom behavior
31. J-cuts at context transitions
32. Content-aware silence preservation
33. Desktop content awareness (understand source video)

---

*This is a living document. Update as decisions are made.*
