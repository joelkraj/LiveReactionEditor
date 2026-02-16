# Mac Migration Plan — Samantha's MacBook

**Goal:** Get LRE-v3 running on Samantha's MacBook M5 for her own 20+ channel reaction system.

**Timeline:** After a few weeks of testing the current system

---

## Phase 1: Mac Setup (Samantha)

### Hardware Requirements
- MacBook with M5 chip (or any Apple Silicon)
- External SSD recommended for video storage (optional)

### Software Installation
1. **Homebrew** — package manager
   ```bash
   /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
   ```

2. **Python 3.13** — via pyenv or brew
   ```bash
   brew install python@3.13
   ```

3. **FFmpeg** — video processing
   ```bash
   brew install ffmpeg
   ```

4. **OBS Studio** — recording
   ```bash
   brew install obs
   ```

5. **Node.js** — for Tauri UI (if building locally)
   ```bash
   brew install node
   ```

6. **Git** — for cloning repo
   ```bash
   brew install git
   ```

### macOS Audio Setup (Critical!)

On Mac, you need **BlackHole** to capture system audio (YouTube live chat) for recording. Wave Link is Windows-only.

#### Step 1: Install BlackHole
```bash
brew install blackhole-2ch
```
Or download from: https://github.com/ExistentialAudio/BlackHole/releases

#### Step 2: Configure OBS
1. Open OBS → Settings → Audio
2. Under "Desktop Audio", select "BlackHole 2ch"
3. Under "Mic/Auxiliary Audio", select your Mac microphone

#### Step 3: Create Audio Routing (Background Music + Chat)
Option A: **Background music only** (simpler)
- Play music in Safari/Music app
- OBS captures via BlackHole

Option B: **Background music + VoiceMeete** (for Discord/live chat)
```bash
# Install VoiceMeete
brew install voicemeeter
```
Then route:
- YouTube live chat audio → BlackHole
- Your mic → OBS Mic input
- Background music → OBS Desktop Audio

#### Step 4: Test
1. Open a YouTube live stream in Chrome/Safari
2. Start recording in OBS
3. Play video → should hear in OBS
4. Speak → should hear your mic
5. Stop recording → check audio sync in playback

### Noise Suppression (instead of NVIDIA Broadcast)
- **Option 1:** macOS Voice Isolation (System Settings → Privacy & Security → Audio Input)
- **Option 2:** Krisp.ai (free Mac app)
- **Option 3:** OBS built-in noise suppression (Filters → Noise Suppression)

---

## Phase 2: Repository Setup

### Option A: Git Clone (Recommended)
```bash
git clone https://github.com/<your-repo>/LiveReactionEditor-v3.git
cd LiveReactionEditor-v3
pip install -r requirements.txt
```

### Option B: Download ZIP
- Push repo to GitHub first
- Samantha downloads and extracts

---

## Phase 3: Profile System Implementation

### Before Migration: Add profile selector

**Option A: CLI flag**
```bash
python cm_api.py --profile samantha research_run ...
```

**Option B: Tauri UI dropdown**
- Profile selector in settings
- Switches workspace to `~/Videos/ContentBot_Samantha`

### Workspace Structure
```
~/Videos/
├── ContentBot_Joel/      # Your current setup
│   ├── lre.db
│   ├── config.yaml
│   └── output/
└── ContentBot_Samantha/  # Her separate instance
    ├── lre.db
    ├── config.yaml
    └── output/
```

---

## Phase 4: Account Setup

### Samantha needs her own:
1. **YouTube accounts** — create 20 channels
2. **OAuth tokens** — via YouTube Studio
3. **Persistent browser profile** — for Playwright uploads

### In DB: Separate operator
```sql
-- Add operator_id to tracks who owns what
ALTER TABLE cm_research_candidates ADD operator_id TEXT;
ALTER TABLE cm_content ADD operator_id TEXT;
```

---

## Phase 5: First Run Checklist

- [ ] Clone repo + install deps
- [ ] Test OBS recording works
- [ ] Test FFmpeg split works
- [ ] Configure YouTube OAuth for her accounts
- [ ] Run research agent test
- [ ] Run full record → split → upload test

---

## Notes

- **Shared research?** Can keep a shared "research" DB and copy briefs to operator DBs
- **Cross-posting:** Eventually she might want to post to TikTok/IG too — install those libs when ready
- **Krisp:** Remind her to enable it before recording

---

## API Keys & Configuration Checklist

### Required API Keys (in `.env` file)

| Key | Purpose | Where to Get |
|-----|---------|--------------|
| `GEMINI_API_KEY` | Primary AI (Gemini Direct) | https://aistudio.google.com/app/apikey |
| `OPENROUTER_API_KEY` | Fallback AI (when Gemini 429) | https://openrouter.ai/keys |
| `YOUTUBE_API_KEY` | Video metadata enrichment | https://console.cloud.google.com/apis/credentials |
| `APIFY_API_TOKEN` | Scraping videos | https://apify.com/store |
| `TELEGRAM_BOT_TOKEN` | Bot for notifications | @BotFather on Telegram |
| `TELEGRAM_CHAT_ID` | Your chat ID | @userinfobot or /getUpdates |

### Local Configuration (in `config.yaml` or `.env`)

| Setting | Current Value | Description |
|---------|--------------|-------------|
| `LRE_DB_PATH` | `~/Videos/ContentBot/lre.db` | SQLite database location |
| `OBS_OUTPUT_PATH` | (check OBS settings) | Where recordings save |
| `WAVE_LINK_MIC` | `Wave Link MicrophoneFX` | Mic input device name |
| `WAVE_LINK_DESKTOP` | `Wave Link Monitor` | Desktop audio device name |

### YouTube Account Setup (per account)

Each YouTube channel needs:
1. **OAuth login** — first-time browser auth via Playwright
2. **Persistent profile** — stored in `workspace/uploader/profiles/<account_id>/`
3. **Credentials stored in DB** — `cm_accounts` table

### Services That Need Setup

- **OBS Studio** — recording software (free, cross-platform)
- **Elgato Wave Link** — audio mixing (Windows/Mac)
- **Krisp.ai** — noise suppression (Mac alternative to NVIDIA Broadcast)
- **Discord** — backup noise suppression

---

## Migration Steps Summary

1. **Push to GitHub** — `git push origin v3`
2. **Samantha clones** — `git clone <repo>`
3. **Create `.env`** — copy `.env.example` and fill in API keys
4. **Install deps** — `pip install -r requirements.txt`
5. **Add YouTube accounts** — run account setup flow
6. **Test workflow** — record → split → upload

---

**Owner:** Joel / Samantha
**Status:** Backlog — will implement after system testing
