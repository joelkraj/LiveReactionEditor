"""
Proactive Strategist — generates unprompted notifications and Telegram messages.

Runs periodically (or on-demand) to check system state and generate
proactive prompts when something needs attention. Connected to both
the in-app notification system and Telegram.

Trigger conditions:
  - Content queue running low (< 3 items scheduled)
  - Account needs login / has errors
  - Analytics show unusual patterns (drop in views, spike in engagement)
  - Scheduled upload is approaching
  - No new content scanned in 24h
  - Daily summary time
"""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from .memory import StrategyMemory
from .classifier import _call_llm, DEFAULT_MODEL

log = logging.getLogger(__name__)

PROACTIVE_PROMPT = """You are the Content Strategist for a YouTube reaction channel operation.

Based on the current system state, generate 1-3 proactive notifications for the creator.
Only generate notifications if there's something genuinely worth flagging. If everything looks fine, return an empty list.

Return ONLY valid JSON (no markdown, no code fences):
[
  {{
    "title": "<short attention-grabbing title, max 60 chars>",
    "message": "<1-2 sentence actionable message>",
    "priority": "<low|medium|high|urgent>",
    "action_type": "<scan|classify|schedule|upload|login|review|none>",
    "telegram": <true if important enough for a phone notification, false otherwise>
  }}
]

Current state:
{state}

Recent memories:
{memories}

Time since last scan: {hours_since_scan}h
Time since last upload: {hours_since_upload}h
Unread notifications: {unread_count}"""


def check_and_notify(
    db,
    workspace_path: str = "",
    api_token: Optional[str] = None,
    llm_model: str = DEFAULT_MODEL,
    telegram_notifier=None,
) -> List[Dict[str, Any]]:
    """Check system state and generate proactive notifications.

    Args:
        db: CMDatabase instance
        workspace_path: For context
        api_token: OpenRouter API key
        llm_model: LLM model to use
        telegram_notifier: Optional TelegramNotifier for phone alerts

    Returns list of generated notifications.
    """
    if not api_token:
        api_token = os.environ.get("LRE_API__TOKEN", "")
    if not api_token:
        return []

    mem = StrategyMemory(db)

    # Quick rule-based checks first (no LLM needed)
    rule_notifs = _rule_based_checks(db, mem)

    # LLM-based proactive check
    llm_notifs = _llm_proactive_check(db, mem, api_token, llm_model)

    all_notifs = rule_notifs + llm_notifs

    # Store and dispatch
    import asyncio
    for notif in all_notifs:
        notif_id = mem.add_notification(
            source="proactive",
            title=notif["title"],
            message=notif["message"],
            priority=notif.get("priority", "medium"),
            action_type=notif.get("action_type", ""),
        )
        notif["id"] = notif_id

        # Send to Telegram if flagged
        if notif.get("telegram") and telegram_notifier:
            try:
                asyncio.run(telegram_notifier.send_message(
                    f"💡 <b>{notif['title']}</b>\n{notif['message']}",
                ))
            except Exception as e:
                log.debug("Telegram send failed: %s", e)

    if all_notifs:
        log.info("Generated %d proactive notifications", len(all_notifs))

    return all_notifs


def _rule_based_checks(db, mem: StrategyMemory) -> List[Dict[str, Any]]:
    """Fast rule-based checks that don't need LLM."""
    notifications = []
    now = datetime.now(timezone.utc)

    all_content = db.get_all_content()
    accounts = db.get_all_accounts()
    jobs = db.get_upload_jobs()

    # Check: accounts needing login
    for account in accounts:
        if account["status"] in ("needs_login", "disconnected"):
            notifications.append({
                "title": f"🔑 {account['name']} needs login",
                "message": f"Account '{account['name']}' is {account['status']}. Connect it to enable uploads.",
                "priority": "high",
                "action_type": "login",
                "telegram": True,
            })

    # Check: jobs stuck in intervention states
    needs_action = [j for j in jobs if j["status"] in ("needs_login", "needs_captcha", "needs_2fa")]
    if needs_action:
        notifications.append({
            "title": f"⚠️ {len(needs_action)} upload(s) need your help",
            "message": "Open the Upload Queue to resolve login/CAPTCHA issues.",
            "priority": "urgent",
            "action_type": "upload",
            "telegram": True,
        })

    # Check: low queue (fewer than 3 items scheduled for the next 48h)
    scheduled = [c for c in all_content if c["status"] == "scheduled"]
    upcoming = []
    cutoff = (now + timedelta(hours=48)).isoformat()
    for item in scheduled:
        if item.get("scheduled_at", "") <= cutoff:
            upcoming.append(item)
    if len(upcoming) < 3 and len(all_content) > 0:
        unclassified = [c for c in all_content if c["status"] == "scanned"]
        if unclassified:
            notifications.append({
                "title": "📦 Content queue running low",
                "message": f"Only {len(upcoming)} items scheduled in the next 48h. {len(unclassified)} unclassified items waiting.",
                "priority": "medium",
                "action_type": "classify",
                "telegram": False,
            })

    return notifications


def _llm_proactive_check(
    db, mem: StrategyMemory,
    api_token: str, llm_model: str,
) -> List[Dict[str, Any]]:
    """LLM-powered proactive check for nuanced insights."""
    all_content = db.get_all_content()
    if not all_content:
        return []

    # Build compact state
    by_status = {}
    for item in all_content:
        s = item.get("status", "unknown")
        by_status[s] = by_status.get(s, 0) + 1

    accounts = db.get_all_accounts()
    acc_info = [f"{a['name']} ({a['status']})" for a in accounts]

    # Time calculations
    now = datetime.now(timezone.utc)
    newest = max(all_content, key=lambda x: x.get("created_at", ""))
    try:
        newest_time = datetime.fromisoformat(newest["created_at"])
        hours_since_scan = (now - newest_time).total_seconds() / 3600
    except (ValueError, TypeError):
        hours_since_scan = 999

    uploaded = [c for c in all_content if c.get("uploaded_at")]
    if uploaded:
        latest_upload = max(uploaded, key=lambda x: x.get("uploaded_at", ""))
        try:
            upload_time = datetime.fromisoformat(latest_upload["uploaded_at"])
            hours_since_upload = (now - upload_time).total_seconds() / 3600
        except (ValueError, TypeError):
            hours_since_upload = 999
    else:
        hours_since_upload = 999

    memories = mem.get_all_memories()
    mem_text = "\n".join(f"[{m['type']}] {m['content']}" for m in memories[:10])

    unread = mem.get_unread_notifications()

    state = json.dumps({
        "total_content": len(all_content),
        "by_status": by_status,
        "accounts": acc_info,
    }, indent=2)

    prompt = PROACTIVE_PROMPT.format(
        state=state,
        memories=mem_text or "(none)",
        hours_since_scan=f"{hours_since_scan:.0f}",
        hours_since_upload=f"{hours_since_upload:.0f}",
        unread_count=len(unread),
    )

    raw = _call_llm(prompt, api_token, model=llm_model, max_tokens=500)
    if not raw:
        return []

    # Parse
    text = raw.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        lines = [l for l in lines if not l.strip().startswith("```")]
        text = "\n".join(lines).strip()

    try:
        items = json.loads(text)
        if isinstance(items, list):
            return [n for n in items if n.get("title") and n.get("message")]
    except json.JSONDecodeError:
        pass

    return []
