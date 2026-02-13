# Content Manager — Full End-to-End Testing Guide

All commands use workspace: `C:\Users\Yeyian PC\Videos\ContentBot`
Run from: `C:\Users\Yeyian PC\Desktop\LiveReactionEditor\LiveReactionEditor-v3`

---

## 1. Account Management

### List accounts
```bash
python cm_api.py list_accounts --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot"
```

### Add a new account
```bash
python cm_api.py add_account --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot" --name "My Channel" --platform youtube --channel-url "https://youtube.com/@mychannel"
```

### Connect account (opens browser for YouTube login)
```bash
python upload_api.py connect_account --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot" --account-id <ACCOUNT_ID>
```
- Browser opens → sign into YouTube → close browser when Studio loads
- Do NOT sign into Chrome itself, only YouTube

### Update account details
```bash
python cm_api.py update_account --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot" --account-id <ID> --name "New Name" --channel-url "https://youtube.com/@newurl"
```

### Update upload caps (separate long/short)
```bash
python cm_api.py update_schedule_rules --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot" --account-id <ID> --max-longs-per-day 2 --max-shorts-per-day 4
```

### Delete account
```bash
python cm_api.py delete_account --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot" --account-id <ID>
```

---

## 2. Content Scanning & Classification

### Scan workspace for new videos
```bash
python cm_api.py scan --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot"
```
Finds new videos in `longform/edited/` and `shorts/` folders.

### List all content
```bash
python cm_api.py list_content --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot"
```

### Filter by status
```bash
python cm_api.py list_content --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot" --status scanned
python cm_api.py list_content --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot" --status classified
python cm_api.py list_content --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot" --status scheduled
python cm_api.py list_content --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot" --status uploaded
```

### Classify all unclassified content (uses Whisper + LLM)
```bash
python cm_api.py classify_all --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot"
```

### Classify a single item
```bash
python cm_api.py classify --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot" --content-id <ID>
```

---

## 3. Metadata Generation (Titles, Descriptions, Tags, Pinned Comments)

### Generate metadata for one item
```bash
python cm_api.py generate_metadata --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot" --content-id <ID>
```
Returns:
- `title_clickbait` — high-energy clickbait title
- `title_descriptive` — SEO-friendly descriptive title
- `title_balanced` — best of both
- `description` — full YouTube description with hashtags
- `tags` — 20 relevant tags
- `pinned_comment` — engagement-driving comment to pin
- `category` — YouTube category

---

## 4. Scheduling

### Auto-schedule all classified content
```bash
python cm_api.py auto_schedule --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot"
```
Assigns each item to an account and time slot, respecting:
- Max longs per day / max shorts per day per account
- Preferred upload times with jitter
- Content type matching

### Manual schedule
```bash
python cm_api.py schedule --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot" --content-id <ID> --account-id <ACCT_ID> --schedule-time "2026-02-14T14:00:00"
```

---

## 5. Upload Pipeline (Playwright)

### Start the upload worker (runs in background)
```bash
python upload_api.py run_worker --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot"
```
The worker polls every 10 seconds for queued jobs and uploads them.

### Check worker status
```bash
python upload_api.py status --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot"
```

### List all upload jobs
```bash
python upload_api.py list_jobs --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot"
```

### Resume a stuck job
```bash
python upload_api.py resume_job --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot" --job-id <JOB_ID>
```

### Cancel a job
```bash
python upload_api.py cancel_job --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot" --job-id <JOB_ID>
```

---

## 6. Run Cycle (All-in-One)

### Full pipeline: scan → classify → metadata → schedule → create jobs
```bash
python cm_api.py run_cycle --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot"
```
Then start the worker to actually upload:
```bash
python upload_api.py run_worker --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot"
```

---

## 7. Analytics & Insights

### Scrape analytics from YouTube Studio (requires connected accounts)
```bash
python cm_api.py scrape_analytics --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot"
```

### Generate AI insights about your content strategy
```bash
python cm_api.py get_insights --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot"
```

### View stats summary
```bash
python cm_api.py stats --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot"
```

---

## 8. Content Strategist (AI Chat)

### Chat with the strategist
```bash
python cm_api.py chat --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot" --message "What should I upload next?"
```

### View chat history
```bash
python cm_api.py chat_history --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot"
```

### View saved memories
```bash
python cm_api.py get_memories --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot"
```

### View notifications
```bash
python cm_api.py get_notifications --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot"
```

### Trigger proactive check (generates notifications + Telegram alerts)
```bash
python cm_api.py proactive_check --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot"
```

---

## 9. Telegram

### Test Telegram bot connection
```bash
python cm_api.py test_telegram --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot"
```
Requires `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` in `.env`.
You must `/start` the bot in Telegram first.

---

## 10. Bulk Metadata Generation

### Generate metadata for ALL items missing it (classified + scheduled)
```bash
python cm_api.py generate_metadata_all --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot"
```
Returns `generated` (count of items processed) and `total_needing` (count that needed it).

---

## 11. Content Reassignment

### Reassign a content item to a different channel/account
```bash
python cm_api.py reassign --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot" --content-id <ID> --account-id <ACCT_ID>
```

---

## 12. Telegram Bot (Full Remote Control)

### Prerequisites
1. Set `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` in `.env`
2. Open Telegram, find your bot, send `/start`

### Start the bot (long-lived polling process)
```bash
python telegram_bot_api.py start --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot"
```

### Available Telegram commands
| Command | Description |
|---------|-------------|
| `/status` | Overview: content counts, accounts, queue |
| `/accounts` | List all accounts with status |
| `/queue` | Show pending upload jobs |
| `/schedule` | Show upcoming scheduled uploads |
| `/insights` | Generate AI content strategy insights |
| `/run_cycle` | Full pipeline: scan → classify → metadata → schedule → jobs |
| `/scan` | Scan workspace for new videos |
| `/classify` | Classify all unclassified content |
| `/metadata` | Generate titles/desc/tags for all items without metadata |
| `/start_uploader` | Start the upload worker |
| `/stop_uploader` | Stop the upload worker |
| `/start_editor` | Start longform batch editor |
| `/stop_editor` | Stop longform batch editor |
| `/start_shorts` | Start shorts factory batch |
| `/stop_shorts` | Stop shorts factory batch |
| `/cancel <job_id>` | Cancel an upload job |
| `/resume <job_id>` | Resume a paused upload job |
| Free text message | Chat with AI content strategist |

### Test sequence for Telegram bot
1. Start bot: `python telegram_bot_api.py start --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot"`
2. Send `/status` — should show 12 content items, 2 accounts
3. Send `/metadata` — should generate metadata for items missing it
4. Send `/schedule` — should list upcoming scheduled uploads
5. Send `/start_uploader` — should start the upload worker
6. Send `/stop_uploader` — should stop it
7. Send a free text like "What should I focus on?" — should get AI strategist response

---

## 13. Operations Panel (UI)

### How to test in the app
1. Open the Content Manager tab
2. Click the **Operations** sub-tab (first tab, ⚡ icon)
3. You should see 4 service cards:
   - **Upload Worker** — start/stop the Playwright upload worker
   - **Longform Batch Editor** — start/stop inbox watching + auto-edit
   - **Shorts Factory Batch** — start/stop shorts inbox watching
   - **Telegram Bot** — start/stop the remote control bot
4. Each card shows a green 🟢 or red 🔴 status indicator
5. Click Start/Stop and verify the indicator toggles
6. Below the services, verify the Quick Actions bar:
   - Run Full Cycle, Scan, Classify All, Auto Schedule, Generate All Metadata, Scrape Analytics, AI Insights
   - Click each and verify no errors in console

---

## 14. Content Detail Panel (UI)

### How to test
1. Go to **Inventory** sub-tab
2. Click any content row — it should expand to show a detail panel
3. Verify the detail panel shows:
   - **Upload Metadata** section (left side):
     - Title (Clickbait), Title (Balanced), Title (Descriptive/SEO)
     - Description (scrollable)
     - Tags (blue pills)
     - Pinned Comment
     - Category
     - If no metadata: shows "Generate" button
   - **Classification** section (right side):
     - Topic, Energy, Virality scores
     - Summary
     - AI Tags (purple pills)
     - Time-Sensitive badge (if applicable)
   - **File Info** section:
     - Path, Size, Duration, Source, Added date
     - Error message (if any)
4. Click the row again — panel should collapse
5. Test the **Channel** dropdown in the row — change assignment and verify it updates

---

## 15. Content Reassignment (UI)

### How to test
1. Go to **Inventory** sub-tab
2. Each row has a **Channel** dropdown column
3. Change the dropdown value — content should reassign to that account
4. Verify by expanding the row or checking `list_content` CLI output

---

## Quick E2E Test Sequence

Run these in order to test the full pipeline:

```bash
# 1. Scan for new content
python cm_api.py scan --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot"

# 2. Classify everything
python cm_api.py classify_all --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot"

# 3. Generate metadata for ALL items
python cm_api.py generate_metadata_all --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot"

# 4. Schedule all
python cm_api.py auto_schedule --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot"

# 5. Start uploader
python upload_api.py run_worker --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot"

# 6. Monitor jobs
python upload_api.py list_jobs --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot"

# 7. After uploads, scrape analytics
python cm_api.py scrape_analytics --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot"

# 8. Get strategic insights
python cm_api.py get_insights --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot"

# 9. Test Telegram
python cm_api.py test_telegram --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot"

# 10. Start Telegram bot for remote control
python telegram_bot_api.py start --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot"
```

### UI E2E Checklist
1. [ ] Open app → Content Manager tab loads with stats bar
2. [ ] Operations tab → all 4 services show status indicators
3. [ ] Operations tab → Start/Stop each service toggles correctly
4. [ ] Operations tab → Quick Actions (Scan, Classify, etc.) execute
5. [ ] Inventory tab → 12 items listed with status, type, topic, virality
6. [ ] Inventory tab → Click row → detail panel expands with metadata
7. [ ] Inventory tab → Detail panel shows 3 title variants, description, tags
8. [ ] Inventory tab → Channel dropdown reassigns content
9. [ ] Schedule tab → shows upcoming scheduled uploads
10. [ ] Upload Queue tab → shows worker status and job list
11. [ ] Analytics tab → shows insights after scrape
12. [ ] Accounts tab → add/delete/connect/update accounts work
13. [ ] Strategist tab → chat with AI, notifications, memories load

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

---

# New Features Testing (Phases A–E)

## Phase A: Agent Context + Action System

### A1. Rich Agent Context (context.py)

The agent now sees ALL DB metrics: per-channel analytics, topic performance, pending content with IDs, and memories.

**Test: Verify context builds without errors**
```bash
python -c "from core.content_manager.db import CMDatabase; from core.content_manager.context import build_agent_context; db = CMDatabase('C:/Users/Yeyian PC/Videos/ContentBot/lre.db'); print(build_agent_context(db))"
```
- [ ] Output shows `=== OPERATION SNAPSHOT ===` with pipeline counts
- [ ] Output shows `=== CHANNEL: <name> [<id>] ===` for each account
- [ ] Each channel profile shows: status, cap, today's usage, remaining slots
- [ ] If analytics scraped: shows 28d metrics (views, CTR, impressions, audience)
- [ ] If videos uploaded: shows topic performance and recent uploads
- [ ] If 2+ accounts with analytics: shows `=== TOPIC × CHANNEL MATRIX ===`
- [ ] Shows `=== PENDING CONTENT ===` with content IDs and classification details
- [ ] Shows `=== MEMORIES ===` if any memories stored

### A2. Action Execution via Chat

The strategist can now execute system actions when you give NL commands.

**Test: Ask the strategist to take action**
```bash
python cm_api.py chat --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot" --message "Scan for new content"
```
- [ ] Response includes `--- Action Results ---`
- [ ] Shows `✅ scan: scan completed` (or similar)
- [ ] `actions_executed` field in JSON output contains the action result

**Test: Schedule content by description**
```bash
python cm_api.py chat --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot" --message "Schedule the next unscheduled video for upload on <channel name>"
```
- [ ] Agent finds content from PENDING CONTENT list using IDs
- [ ] Emits `schedule` action with correct content_id and account_id
- [ ] Action result shows success or descriptive error

**Test: Multiple actions in one message**
```bash
python cm_api.py chat --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot" --message "Classify all unclassified content and then auto-schedule everything"
```
- [ ] Agent emits 2 actions: `classify_all` + `auto_schedule`
- [ ] Both appear in `--- Action Results ---`
- [ ] Each shows ✅ or ❌ independently

**Test: Upload now command**
```bash
python cm_api.py chat --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot" --message "Upload <video name> right now"
```
- [ ] Agent resolves video name to content_id from context
- [ ] Emits `upload_now` action
- [ ] If content has no account assigned: shows descriptive error
- [ ] If content already uploading: shows "already has an active upload job"

**Test: Ambiguous content reference**
```bash
python cm_api.py chat --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot" --message "Upload the reaction video"
```
- [ ] If multiple matches: agent lists candidates and asks for clarification
- [ ] Does NOT guess or emit actions for wrong content

### A3. Chat History Source Tracking

**Test: Verify source field stored**
```bash
python cm_api.py chat --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot" --message "Hello"
python cm_api.py chat_history --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot"
```
- [ ] Messages in history include `source: "panel"` field

### A4. Error Handling

**Test: Malformed action (if LLM emits bad JSON)**
The system handles this gracefully — no crash, logs a warning.
```bash
python test_phase_a.py
```
- [ ] All 8 smoke tests pass
- [ ] "Malformed JSON handled gracefully" test passes

**Test: Partial action failure**
If one action in a multi-action block fails, earlier successful actions are NOT rolled back:
- [ ] Agent reports per-action status (✅ for succeeded, ❌ for failed)
- [ ] Agent explains the failure conversationally

### A5. Strategist Panel (UI)

1. [ ] Open app → Content Manager → Strategist tab
2. [ ] Send "What's my current status?" — response includes rich channel data
3. [ ] Send "Scan for new content" — response includes action results with ✅
4. [ ] Send "What topics perform best on each channel?" — response uses topic×channel matrix
5. [ ] Chat history loads correctly with all messages

---

## Phase B: Telegram → Strategist Bridge

Free-text Telegram messages now route through the Content Strategist for NL understanding and action execution. Messages are tagged `source="telegram"` in chat history.

### B1. NL Chat via Telegram

**Prerequisite:** Set `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` in `.env`, start bot:
```bash
python telegram_bot_api.py start --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot"
```

**Test: Free-text routes to strategist**
1. Send any message like "What's my status?" to the bot
2. - [ ] Bot replies "🧠 Thinking..." then sends strategist response
3. - [ ] Response includes rich context data (channel names, content counts)
4. - [ ] NOT "Use /help to see available commands"

**Test: Action execution from Telegram**
1. Send "Scan for new content" to the bot
2. - [ ] Bot executes scan action
3. - [ ] Response includes `--- Action Results ---` with ✅ scan result

**Test: Multi-action from Telegram**
1. Send "Classify everything and auto-schedule"
2. - [ ] Both `classify_all` and `auto_schedule` actions execute
3. - [ ] Each action shows individual ✅/❌ result

### B2. Source Tracking

**Test: Telegram messages tagged correctly**
```bash
# After sending messages via Telegram, check history:
python cm_api.py chat_history --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot"
```
- [ ] Telegram messages show `source: "telegram"`
- [ ] Panel messages show `source: "panel"`
- [ ] Both appear in the same unified chat history

### B3. Intervention Replies Still Work

**Test: CAPTCHA/2FA codes not intercepted by strategist**
1. If a pending CAPTCHA reply is set (upload job needs intervention)
2. Send a code like "123456" to the bot
3. - [ ] Code is handled by intervention logic, NOT sent to strategist
4. - [ ] Job status updates to "queued"

### B4. Help Command Updated

**Test: /help shows NL chat info**
1. Send `/help` to the bot
2. - [ ] Help text includes "� Natural Language" section
3. - [ ] Shows example NL commands ("Upload the Trump video now on Main")

### B5. Long Responses

**Test: Responses >4000 chars split correctly**
1. Send a complex question that generates a long response
2. - [ ] Response arrives as multiple messages if >4000 chars
3. - [ ] No truncation or data loss

---

## Phase C: Proactive Proposals with Auto-Execute

The proactive system now generates **proposals** (actions with auto-execute timeout) in addition to notifications. Proposals are stored in `cm_proposals` table and shown in agent context.

### C1. Proposal Generation

**Test: Run proactive check**
```bash
python cm_api.py proactive_check --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot"
```
- [ ] Returns JSON with `notifications`, `proposals`, and `auto_executed` keys
- [ ] If content needs scheduling: LLM may generate a proposal with `schedule` action
- [ ] If time-sensitive content detected: proposal has short `auto_execute_minutes` (15min)

### C2. Proposal State in Context

**Test: Active proposals show in agent context**
```bash
python -c "from core.content_manager.db import CMDatabase; from core.content_manager.memory import StrategyMemory; from core.content_manager.context import build_agent_context; db = CMDatabase('C:/Users/Yeyian PC/Videos/ContentBot/lre.db'); mem = StrategyMemory(db); mem.create_proposal('Test proposal', [{'action': 'scan'}], 30); print(build_agent_context(db, memory=mem))"
```
- [ ] Output includes `=== ACTIVE PROPOSALS ===` section
- [ ] Proposal shows ID, reasoning, actions, auto-execute time

### C3. Telegram Proposal Approval

**Prerequisite:** Start bot and have a pending proposal.

**Test: Approve a proposal**
1. Send `approve <proposal_id>` to the bot
2. - [ ] Bot replies "⚡ Executing proposal..."
3. - [ ] Actions execute and results are shown (✅/❌)
4. - [ ] Proposal status changes to "approved"

**Test: Reject a proposal**
1. Send `reject <proposal_id>` to the bot
2. - [ ] Bot replies "🚫 Proposal rejected."
3. - [ ] Proposal status changes to "rejected"

**Test: Already-resolved proposal**
1. Try to approve an already-approved proposal
2. - [ ] Bot replies "⚠️ Proposal already approved"

### C4. Auto-Execute

**Test: Proposals auto-execute after timeout**
1. Create a proposal with `auto_execute_minutes=1` (1 minute for testing)
2. Wait 1+ minute, then run proactive check again
3. - [ ] `auto_executed` list contains the expired proposal
4. - [ ] Proposal status is "executed", resolved_by is "auto"
5. - [ ] Actions were actually executed

### C5. Telegram Proposal Notification

**Test: Proposals sent to Telegram (when bot is running + proactive check fires)**
- [ ] Telegram receives message with ⚡ Proposal header
- [ ] Shows proposal ID, reasoning, actions, auto-execute countdown
- [ ] Shows reply instructions: "approve <id>" / "reject <id>"

---

## Phase E: God Mode Thumbnails
*(Tests will be added when Phase E is implemented)*

- [ ] Metadata generation includes `thumbnail_visual_prompt`, `thumbnail_expression`, `thumbnail_text`
- [ ] Keyframe extraction picks high-energy frame
- [ ] AI background generation works via API
- [ ] Face bank PNGs load correctly from `assets/face_bank/`
- [ ] Three-layer compositing produces 1280×720 thumbnail
- [ ] Saturation/contrast polish applied
- [ ] 3 variants generated for A/B testing
- [ ] Thumbnail uploaded during YouTube Studio upload flow
- [ ] Strategist can execute `generate_thumbnail` / `select_thumbnail` actions
- [ ] Telegram sends 3 options, user replies A/B/C to approve
