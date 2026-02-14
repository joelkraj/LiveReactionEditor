# Content Manager — Testing Guide

Every test is designed to run from the **app UI** or **Telegram**. No terminal commands needed unless noted as a one-time prerequisite.

---

## Prerequisites (one-time setup)

1. **Start the app:** `npx tauri dev` from `lre-app/`
2. **Telegram:** Set `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` in `.env`, send `/start` to your bot in Telegram
3. **Face bank (Phase E):** Place transparent-background PNG cutouts in `assets/face_bank/` — `shocked.png`, `laughing.png`, `disgusted.png`, `angry.png`, `crying.png`, `scared.png`, `excited.png`, `confused.png`
4. **AI keys:** Set `GEMINI_API_KEY` in `.env` (primary). Optionally set `OPENROUTER_API_KEY` for fallback. Thumbnails use Nano Banana (Gemini) — falls back to keyframe extraction without a key.

---

## 1. Accounts

**In app → Content Manager → 📺 Accounts tab**

- [ ] **Add account** — Type a name + optional channel URL → click ➕ Add Account
- [ ] **Edit account** — Click ✏️ Edit → change name, URL, description footer, daily caps → 💾 Save
- [ ] **Delete account** — Click 🗑️ Delete → account removed from list
- [ ] **Connect account** — (requires CLI once): `python upload_api.py connect_account --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot" --account-id <ID>` → browser opens → sign into YouTube → close when Studio loads

**Via Telegram:**
- [ ] Send `/accounts` → lists all accounts with connection status

---

## 2. Content Pipeline (Scan → Classify → Metadata → Schedule)

**In app → Content Manager → ⚡ Operations tab**

Click these Quick Action buttons in order:

| # | Button | What it does | Check |
|---|--------|-------------|-------|
| 1 | 🔍 **Scan** | Finds new videos in `edited/` and `shorts/` | New items appear in Inventory |
| 2 | 🧠 **Classify All** | Whisper + LLM classifies each video | Items get topic, energy, virality |
| 3 | 📝 **Generate All Metadata** | LLM generates titles, desc, tags for each | Items show 3 title variants |
| 4 | 📅 **Auto Schedule** | Assigns times & accounts respecting caps | Items move to "scheduled" |

Or do it all at once:
- [ ] Click 🔄 **Run Full Cycle** — runs scan → classify → metadata → schedule → create upload jobs

**Via Telegram (same pipeline):**
- [ ] Send `/scan` → scans for new videos
- [ ] Send `/classify` → classifies all unclassified
- [ ] Send `/metadata` → generates metadata for all missing
- [ ] Send `/run_cycle` → full pipeline in one command

---

## 3. Inventory & Content Details

**In app → Content Manager → 📦 Inventory tab**

- [ ] Content list shows all items with status, type, topic, virality columns
- [ ] **Filter bar** — click status filters (scanned, classified, scheduled, uploaded, all)
- [ ] **Click any row** → detail panel expands showing:
  - **Upload Metadata** (left): 3 title variants, description, tags (blue pills), pinned comment, category
  - **Classification** (right): topic, energy, virality, summary, AI tags (purple pills)
  - **File Info**: path, size, duration, source, added date
- [ ] Click row again → panel collapses
- [ ] **Channel dropdown** in row → change it → content reassigns to that account
- [ ] **Generate button** (if no metadata) → generates metadata for that item

---

## 4. Scheduling & Upload

**In app → Content Manager → 📅 Schedule tab**

- [ ] Shows upcoming scheduled uploads grouped by date
- [ ] Each item shows time, channel, type badge
- [ ] **✏️ Edit time** — click edit → pick new datetime → save
- [ ] **⚡ Upload Now** — click to immediately queue for upload
- [ ] **🗑️ Delete** — removes from schedule (confirm dialog)

**In app → Content Manager → 📤 Upload Queue tab**

- [ ] Shows worker status (running/stopped)
- [ ] Lists jobs: active, queued, needs action, completed
- [ ] **Needs Action** section highlights jobs needing login/CAPTCHA/2FA

**In app → Content Manager → ⚡ Operations tab → Services**

- [ ] Click ▶️ **Start** on Upload Worker → 🟢 turns green
- [ ] Worker processes queued jobs automatically
- [ ] Click ⏹ **Stop** → 🔴 turns red

**Via Telegram:**
- [ ] Send `/schedule` → lists upcoming uploads
- [ ] Send `/queue` → shows upload job status
- [ ] Send `/start_uploader` → starts upload worker
- [ ] Send `/stop_uploader` → stops it
- [ ] Send `/cancel <job_id>` → cancels stuck job
- [ ] Send `/resume <job_id>` → resumes paused job

---

## 5. Analytics

**In app → Content Manager → 📊 Analytics tab**

- [ ] Click 📡 **Scrape Analytics** → opens YouTube Studio browser, scrapes channel + video metrics
- [ ] Channel cards appear showing: views, watch time, subscribers, CTR, impressions
- [ ] Click a channel card → expands to show detailed metrics
- [ ] Click 🧠 **Generate Insights** → AI analyzes all data and shows strategic recommendations

**Via Telegram:**
- [ ] Send `/insights` → returns AI-generated content strategy insights

---

## 6. Services (Start/Stop)

**In app → Content Manager → ⚡ Operations tab → Services grid**

| Service | Start | Stop | Check |
|---------|-------|------|-------|
| Upload Worker | ▶️ Start | ⏹ Stop | 🟢/🔴 indicator toggles |
| Longform Batch Editor | ▶️ Start | ⏹ Stop | 🟢/🔴 indicator toggles |
| Shorts Factory Batch | ▶️ Start | ⏹ Stop | 🟢/🔴 indicator toggles |
| Telegram Bot | ▶️ Start | ⏹ Stop | 🟢/🔴 indicator toggles |

**Via Telegram (once bot is running):**
- [ ] `/start_uploader` / `/stop_uploader`
- [ ] `/start_editor` / `/stop_editor`
- [ ] `/start_shorts` / `/stop_shorts`

---

## 7. AI Strategist Chat

**In app → Content Manager → 🧠 Strategist tab**

The chat box at bottom lets you talk to the AI strategist in natural language. It sees your full system state (inventory, analytics, schedule, accounts).

### Basic chat
- [ ] Type "What's my current status?" → response includes channel names, content counts, schedule info
- [ ] Type "What topics perform best on each channel?" → response uses analytics data

### Action execution (Phase A)
The strategist can take actions when you ask:

- [ ] Type **"Scan for new content"** → response includes `--- Action Results ---` with ✅ scan result
- [ ] Type **"Classify all unclassified content and auto-schedule everything"** → 2 actions execute (classify_all + auto_schedule), each with ✅/❌
- [ ] Type **"Schedule the Trump video on [channel name]"** → agent finds content by name, emits schedule action
- [ ] Type **"Upload [video name] right now"** → agent resolves to content_id, emits upload_now action
- [ ] Type **"Upload the reaction video"** (ambiguous) → agent lists candidates and asks for clarification

### Notifications & Memories
- [ ] Click 🔔 bell button → notifications panel opens on right side
- [ ] Click **Check Now** → triggers proactive check, new notifications appear
- [ ] Click a notification → marks as read
- [ ] Click 💾 button → memories panel shows what the strategist remembers

**Via Telegram (same NL chat — Phase B):**

Any free-text message goes through the strategist:
- [ ] Send **"What's my status?"** → bot replies with rich context (not "Use /help")
- [ ] Send **"Scan for new content"** → action executes, shows ✅ result
- [ ] Send **"Classify everything and auto-schedule"** → both actions execute
- [ ] Send `/help` → includes "💬 Natural Language" section with example commands
- [ ] Long responses (>4000 chars) → split into multiple messages, no truncation

### Source tracking
- [ ] After chatting from both UI and Telegram, chat history in Strategist tab shows messages from both sources
- [ ] UI messages tagged `panel`, Telegram messages tagged `telegram`

---

## 8. Proactive Proposals (Phase C)

The system proactively suggests actions with auto-execute timeouts.

### Trigger proposals

**In app → 🧠 Strategist tab:**
- [ ] Click **Check Now** (🔔 button) → if content needs attention, proposals appear in notifications

### Telegram proposal workflow

- [ ] When a proposal fires, Telegram receives message with ⚡ **Proposal** header showing:
  - Proposal ID, reasoning, proposed actions, auto-execute countdown
  - Instructions: "approve \<id\>" / "reject \<id\>"
- [ ] Send **`approve <id>`** → bot replies "⚡ Executing proposal..." → actions run → ✅/❌ results shown
- [ ] Send **`reject <id>`** → bot replies "🚫 Proposal rejected."
- [ ] Try approving an already-resolved proposal → "⚠️ Proposal already approved"

### Auto-execute
- [ ] Proposals that aren't approved/rejected within their timeout auto-execute on next proactive check
- [ ] Auto-executed proposals show `resolved_by: "auto"` in the system

### Context awareness
- [ ] In Strategist chat, type "Are there any pending proposals?" → agent sees active proposals in its context and responds accordingly

---

## 9. God Mode Thumbnails (Phase E)

Three-layer AI thumbnails: AI background + face cutout + bold text overlay.

### Setup
- [ ] Populate `assets/face_bank/` with expression PNGs (see Prerequisites)
- [ ] `GEMINI_API_KEY` must be set for AI backgrounds (Nano Banana)

### Generate thumbnails via Strategist

**In app → 🧠 Strategist tab:**
- [ ] Type **"Generate thumbnails for [video name]"** → agent executes `generate_thumbnail` action
- [ ] Response shows ✅ with variant info (3 variants generated)
- [ ] Check `thumbnails/<content_id>/` folder for 3 JPEGs (1280×720 each)

**Via Telegram:**
- [ ] Send **"Generate thumbnails for the [video name]"** → same result via Telegram

### Select a thumbnail

**In app → 🧠 Strategist tab:**
- [ ] Type **"Select thumbnail variant 2 for [video name]"** → agent executes `select_thumbnail` with `variant_index: 1`

**Via Telegram:**
- [ ] Send **"Select thumbnail 1 for [video name]"** → selects variant

### Metadata includes thumbnail fields
- [ ] After generating metadata (via Run Full Cycle or Generate All Metadata), expand a content item in Inventory
- [ ] Metadata should include: `thumbnail_visual_prompt`, `thumbnail_expression`, `thumbnail_text`

### Visual quality checks
Open the generated JPEGs in `thumbnails/<content_id>/`:
- [ ] Background fills entire 1280×720 canvas (no black bars)
- [ ] If face bank populated: face cutout on right side, ~65% height
- [ ] Bold text overlay in upper-left, high contrast, readable at small sizes
- [ ] Colors saturated and contrast-boosted
- [ ] Without `GEMINI_API_KEY`: falls back to video keyframe as background — still valid composites

---

## Full E2E Walkthrough

This is the complete happy-path test using only UI + Telegram.

### Part 1: Setup (UI)
1. [ ] Open app → Content Manager tab loads
2. [ ] Go to **📺 Accounts** → add 2 accounts, set daily caps
3. [ ] Connect each account (one-time CLI: `python upload_api.py connect_account ...`)

### Part 2: Pipeline (UI)
4. [ ] Go to **⚡ Operations** → click 🔄 **Run Full Cycle**
5. [ ] Go to **📦 Inventory** → verify items scanned, classified, have metadata, scheduled
6. [ ] Click a row → verify detail panel shows titles, description, tags, classification
7. [ ] Change a channel assignment via dropdown → verify it updates

### Part 3: Upload (UI)
8. [ ] Go to **⚡ Operations** → Start **Upload Worker** (▶️)
9. [ ] Go to **📤 Upload Queue** → watch jobs process
10. [ ] Stop worker when done (⏹)

### Part 4: Analytics (UI)
11. [ ] Go to **📊 Analytics** → click 📡 **Scrape Analytics**
12. [ ] Verify channel cards show metrics
13. [ ] Click 🧠 **Generate Insights** → AI recommendations appear

### Part 5: Strategist (UI)
14. [ ] Go to **🧠 Strategist** → type "How's my channel doing?" → rich response
15. [ ] Type "Scan for new content" → ✅ action result
16. [ ] Click 🔔 **Check Now** → notifications/proposals appear

### Part 6: Telegram
17. [ ] Go to **⚡ Operations** → Start **Telegram Bot** (▶️)
18. [ ] In Telegram: `/status` → overview of content, accounts, queue
19. [ ] In Telegram: "What should I upload next?" → AI strategist response
20. [ ] In Telegram: "Generate thumbnails for [video]" → ✅ thumbnails created
21. [ ] In Telegram: `/run_cycle` → full pipeline runs
22. [ ] If proposal received: `approve <id>` → actions execute

### Part 7: Thumbnails (UI + Telegram)
23. [ ] In Strategist: "Generate thumbnails for [video name]" → 3 variants created
24. [ ] Check `thumbnails/` folder → JPEGs are 1280×720, look good
25. [ ] In Strategist: "Select thumbnail 1 for [video name]" → selected

---

## 10. AI Health Check

Quick verification that the Gemini-first AI stack is working.

**In app → 🧠 Strategist tab:**
- [ ] Type **"Hello, what models are you using?"** → response arrives (confirms Gemini Direct is reachable)
- [ ] If Gemini is down, response still arrives via OpenRouter fallback (check logs for `gemini_fallback` warning)

**Quick classification test:**
- [ ] Drop a short video in the workspace, click 🔍 Scan, then 🧠 Classify All
- [ ] Check logs — should show `LLM response` with Gemini model name, not OpenRouter

**Thumbnail AI test:**
- [ ] Generate thumbnails for any content → background should be AI-generated (not a keyframe)
- [ ] Logs show `Nano Banana generated background` → confirms `gemini-2.5-flash-image` is working

---

## Troubleshooting

| Issue | Fix |
|-------|-----|
| "unsupported browser" page | Fixed — modern Chrome user-agent + auto-dismiss |
| Browser closes instantly on connect | Fixed — polls for page close instead of event |
| `python-telegram-bot` not installed | `pip install python-telegram-bot` |
| Telegram "Chat not found" | Open Telegram, find your bot, tap `/start` |
| Jobs stuck on `ui_changed` | Cancel job, reconnect account, retry |
| `playwright install chromium` needed | `python -m playwright install chromium` |
| Strategist says "I don't have context" | Run a scan first so the DB has content |
| Thumbnails fail with no face | Populate `assets/face_bank/` with expression PNGs |
| AI background returns None | Set `GEMINI_API_KEY` in `.env` — falls back to keyframe without it |
| Gemini 429 errors in logs | Rate limited — system auto-falls back to OpenRouter. Check quota in Google Cloud console |
| `google-genai` import error | Run `pip install google-genai` |
| Classification returns None | Check `GEMINI_API_KEY` is valid. Try `python -c "from core.ai_client import get_client; c = get_client(); print(c.chat(task='routine', prompt='hello'))"` |
