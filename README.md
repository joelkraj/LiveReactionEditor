# LiveReactionEditor

A professional tool for reaction content creators featuring:
- **Live Chat Simulation** — AI-generated Twitch-style chat running during recording via OBS Browser Source
- **Auto Editor** — Deterministic long-form video editor with cuts + instant zoom snaps

## Quick Start

```bash
# Install Python dependencies
pip install -r requirements.txt

# Run live chat (real-time)
python main_live.py --device-mic "Your Mic" --device-desktop "Your Desktop Audio"

# Run auto editor (post-record)
python main_editor.py input.mp4 output.mp4
```

## Project Structure

```
├── core/                 # Python backend (audio, whisper, chat, video)
├── tauri-app/            # Tauri v2 desktop application
├── overlay-browser/      # OBS browser source overlay
├── web-app/              # Next.js frontend (Vercel)
├── llm-proxy/            # LLM API proxy (Railway/Fly.io)
├── prompts/              # Versioned prompt templates
└── tests/                # Test suite
```

## Tech Stack

- **Desktop App:** Tauri v2 + React + TypeScript
- **Python Backend:** faster-whisper, sounddevice, OpenCV, FFmpeg
- **Web:** Next.js 14, Supabase, Stripe
- **AI:** OpenRouter (Grok 4.1 Fast, Gemini Flash, etc.)

## Documentation

See [full-plan.md](full-plan.md) for the complete technical specification.
See [implementation-phases.md](implementation-phases.md) for the implementation roadmap.
