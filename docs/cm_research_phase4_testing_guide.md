# AI Content Researcher — Phase 4 Testing Guide

This guide is focused on the new Research + Session + Swipe File features.
It mirrors the checklist style of `cm_testing_guide.md` so you can run full validation quickly.

---

## Prerequisites (one-time setup)

1. **Start the app:** `npx tauri dev` from `lre-app/`
2. **Workspace exists:** `C:\Users\Yeyian PC\Videos\ContentBot`
3. **DB exists:** `C:\Users\Yeyian PC\Videos\ContentBot\lre.db`
4. **Have test candidates:** run at least one research run so candidates exist
5. **If testing full recording flow:** OBS can write recordings into `research/sessions/`

---

## 1. Research Subview — Core UI Validation

**In app → Content Manager → 🔬 Research tab**

- [ ] Tab opens and candidate table loads (no crash)
- [ ] **Run Research** button opens form
- [ ] Form fields work: Mode, Queries, Target Account (optional), Quota (optional)
- [ ] Submit a run → candidate list refreshes with new rows
- [ ] **Generate Briefs** updates candidates with brief data
- [ ] Filters work:
  - [ ] Mode filter (all / longform / shorts)
  - [ ] Status filter (`discovered`, `briefed`, `approved`, `queued`, `swipe_file_ready`, `recorded`, `rejected`)
- [ ] Candidate row expand/collapse works
- [ ] Brief panel renders fields when available (angle/hook/tags/etc)

---

## 2. Candidate Lifecycle Actions

**In app → Content Manager → 🔬 Research tab**

For a **discovered/briefed** candidate:
- [ ] Click **Approve** → status becomes `approved`
- [ ] Click **Reject** → status becomes `rejected`

For an **approved longform** candidate:
- [ ] Click **Queue** → status becomes `queued`

For an **approved shorts** candidate:
- [ ] Click **Queue SF** → status becomes `swipe_file_ready`

General checks:
- [ ] Status chips/colors update correctly
- [ ] Actions disappear when status no longer eligible

---

## 3. Session Player (Queue + Recording + Session Rows)

**In app → Content Manager → 🔬 Research tab → Session Recording panel**

### Queue build
- [ ] Set session type to **Longform**, click **Build Queue**
- [ ] Queue count appears (`Queue: N candidates`)
- [ ] Queue filename appears (`research_longform_queue_*.json`)
- [ ] Repeat with **Shorts**, verify `research_shorts_queue_*.json`

### Start/stop recording
- [ ] Click **Start Recording**
- [ ] Recording indicator changes to active (🔴)
- [ ] Marker file appears in panel (`research_*_markers.json`)
- [ ] Session ID appears in panel
- [ ] Click **Stop Recording**
- [ ] Recording indicator returns to idle

### Session history chips
- [ ] Recent session chips render below runs
- [ ] Chips show `session_type`, kept/skipped counts, and status

---

## 4. Swipe File Subview (Embedded Player + Fast Actions)

**In app → Content Manager → 📱 Swipe File tab**

- [ ] Shorts candidates load
- [ ] Embed works for supported URLs:
  - [ ] YouTube (watch/shorts)
  - [ ] TikTok
  - [ ] Instagram reel/post
- [ ] Unsupported URL shows fallback with **Open in browser** link

### Actions
- [ ] **Approve (✓ / key `a`)** updates candidate status
- [ ] **Reject (✕ / key `x`)** updates candidate status
- [ ] **Queue (⏩ / key `q`)** sets status to `swipe_file_ready`

### Navigation
- [ ] Previous/Next buttons work
- [ ] Keyboard nav works: `←/k` previous, `→/j` next
- [ ] Candidate index indicator updates (`x / total`)

---

## 5. Research Session Auto-Slicer + Feedback Loop

This validates recording output gets split and fed back into the pipeline.

### Expected behavior after a recording finishes
- [ ] Marker + video pair is processed
- [ ] Kept segments are sliced to:
  - [ ] `longform/research_inbox/` for longform sessions
  - [ ] `shorts_factory/research_inbox/` for shorts sessions
- [ ] Candidate feedback is logged:
  - [ ] kept reactions logged as `reacted`
  - [ ] skipped markers logged as `skipped`
- [ ] Candidate statuses updated:
  - [ ] kept → `recorded`
  - [ ] skipped → `rejected`
- [ ] Research session record reflects completion and counts

### Session record linkage check
- [ ] Started session is updated (not duplicated) when slicer completes
- [ ] `completed_at` is set after slicing

---

## 6. Analytics Backfill → Research Candidates

**In app → Content Manager → 📊 Analytics tab**

- [ ] Click **Scrape Analytics**
- [ ] Command succeeds and returns/records backfill count
- [ ] Existing candidate/content links receive feedback view backfill where applicable

---

## 7. Strategist Integration (Research Actions)

**In app → Content Manager → 🧠 Strategist tab**

Use explicit requests so action blocks are easy to verify.

- [ ] “Run research for shorts with queries: nba highlights, ufc reactions”
  - [ ] Executes `run_research`
- [ ] “Approve candidate <candidate_id>”
  - [ ] Executes `approve_candidate`
- [ ] “Reject candidate <candidate_id> with note low fit”
  - [ ] Executes `reject_candidate`
- [ ] “Queue candidate <candidate_id> for swipe file”
  - [ ] Executes `queue_candidate` with `swipe_file_ready`
- [ ] “Build a research shorts queue of 20”
  - [ ] Executes `build_research_queue`
- [ ] “Start a research session record for shorts”
  - [ ] Executes `start_research_session` (DB session record)
- [ ] “Stop research session <session_id> as complete”
  - [ ] Executes `stop_research_session`

Validation:
- [ ] Response includes `--- Action Results ---` with ✅/❌ per action
- [ ] Research UI refreshes candidates/runs/sessions after research actions

---

## 8. Direct CLI Verification (Optional but Recommended)

From repo root (`LiveReactionEditor-v3`):

### Build queue files
- [ ] `python cm_api.py research_build_queue --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot" --session-type research_longform --limit 20`
- [ ] `python cm_api.py research_build_queue --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot" --session-type research_shorts --limit 20`

### Session lifecycle
- [ ] `python cm_api.py research_session_start --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot" --session-type research_longform --marker-file-path "C:\Users\Yeyian PC\Videos\ContentBot\research\sessions\manual_test_markers.json"`
- [ ] Copy returned `session_id`
- [ ] `python cm_api.py research_session_stop --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot" --session-id <SESSION_ID> --session-status complete`

### Session listing
- [ ] `python cm_api.py research_sessions --workspace-path "C:\Users\Yeyian PC\Videos\ContentBot" --limit 20`
- [ ] Verify new/updated session appears with expected status

---

## 9. Full Research E2E Walkthrough (Happy Path)

1. [ ] Run shorts research in Research tab
2. [ ] Generate briefs
3. [ ] Approve several shorts candidates
4. [ ] Queue them with **Queue SF**
5. [ ] Open Swipe File, review with keyboard (`j/k/a/x/q`)
6. [ ] Build shorts queue in Research session panel
7. [ ] Start recording (hotkey logger)
8. [ ] During recording: use `1` start, `2` end, `3` skip, `r` offset, `s` stop
9. [ ] Stop recording from UI
10. [ ] Confirm session chip updates with status + kept/skipped counts
11. [ ] Confirm sliced outputs land in `shorts_factory/research_inbox/`
12. [ ] Confirm candidate statuses transition to `recorded` / `rejected`

---

## Troubleshooting

| Issue | Fix |
|------|-----|
| Start Recording fails immediately | Ensure Python env is available and hotkey logger dependencies are installed (`keyboard`) |
| Queue count is 0 | Make sure candidates were approved and queued (`queued` for longform, `swipe_file_ready` for shorts) |
| No embedded video in Swipe File | URL may be unsupported; use “Open in browser” fallback |
| Session appears but counts stay 0 | Ensure marker/video pair actually got sliced; verify marker timestamps and that auto-slicer ran |
| Duplicate session rows | Verify marker path consistency; session linkage uses marker file path |
| No analytics backfill effect | Candidate must be linked to content with matching analytics records |
| Strategist action fails | Use explicit IDs (`candidate_id`, `session_id`) and retry with less ambiguous prompt |
