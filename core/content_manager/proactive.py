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
You proactively identify opportunities and issues, then PROPOSE actions.

Based on the current system state, generate 0-3 items. Each can be:
- A notification (inform the user)
- A proposal (suggest an action with auto-execute timeout)

Return ONLY valid JSON (no markdown, no code fences):
[
  {{
    "type": "notification|proposal",
    "title": "<short title, max 60 chars>",
    "message": "<1-2 sentence explanation>",
    "priority": "<low|medium|high|urgent>",
    "telegram": true,
    "actions": [{{"action": "upload_now", "content_id": "abc"}}],
    "auto_execute_minutes": 30
  }}
]

Rules:
- Only generate items if genuinely useful. Empty list is fine.
- For proposals: include the actions array with valid action specs.
- Use content_id / account_id from the SYSTEM STATE.
- auto_execute_minutes: how long to wait before executing without approval (15-60).
- For notifications: omit actions array.
- Flag time-sensitive content (news, drama, trending) as urgent with short auto-execute (15min).

Available actions: upload_now, schedule, reschedule, reassign, classify, classify_all, auto_schedule, scan, run_cycle, generate_metadata

--- SYSTEM STATE ---
{state}

Time since last scan: {hours_since_scan}h
Time since last upload: {hours_since_upload}h"""


def check_and_notify(
    db,
    workspace_path: str = "",
    api_token: Optional[str] = None,
    llm_model: str = DEFAULT_MODEL,
    telegram_notifier=None,
) -> Dict[str, Any]:
    """Check system state: generate notifications and proposals, auto-execute due proposals.

    Returns dict with:
      - notifications: List of generated notifications
      - proposals: List of new proposals created
      - auto_executed: List of proposals that were auto-executed
    """
    if not api_token:
        api_token = os.environ.get("LRE_API__TOKEN", "")
    if not api_token:
        return {"notifications": [], "proposals": [], "auto_executed": []}

    mem = StrategyMemory(db)

    # --- Phase 1: Auto-execute due proposals ---
    auto_executed = _auto_execute_due(db, mem, workspace_path)

    # --- Phase 2: Rule-based checks ---
    rule_notifs = _rule_based_checks(db, mem)

    # --- Phase 3: LLM-based proactive check ---
    llm_items = _llm_proactive_check(db, mem, workspace_path, api_token, llm_model)

    # Separate into notifications and proposals
    all_notifs = rule_notifs
    new_proposals = []

    for item in llm_items:
        if item.get("type") == "proposal" and item.get("actions"):
            # Create proposal
            proposal_id = mem.create_proposal(
                reasoning=f"{item.get('title', '')}: {item.get('message', '')}",
                actions=item["actions"],
                auto_execute_minutes=item.get("auto_execute_minutes", 30),
            )
            item["proposal_id"] = proposal_id
            new_proposals.append(item)
        else:
            all_notifs.append(item)

    # Store notifications and dispatch
    import asyncio
    for notif in all_notifs:
        notif_id = mem.add_notification(
            source="proactive",
            title=notif.get("title", "Alert"),
            message=notif.get("message", ""),
            priority=notif.get("priority", "medium"),
            action_type=notif.get("action_type", ""),
        )
        notif["id"] = notif_id

        if notif.get("telegram") and telegram_notifier:
            try:
                asyncio.run(telegram_notifier.send_message(
                    f"💡 <b>{notif['title']}</b>\n{notif['message']}",
                ))
            except Exception as e:
                log.debug("Telegram send failed: %s", e)

    # Send proposals to Telegram
    for prop in new_proposals:
        if prop.get("telegram") and telegram_notifier:
            auto_min = prop.get("auto_execute_minutes", 30)
            actions_desc = ", ".join(a.get("action", "?") for a in prop.get("actions", []))
            try:
                asyncio.run(telegram_notifier.send_message(
                    f"⚡ <b>Proposal [{prop['proposal_id']}]</b>\n"
                    f"{prop.get('title', '')}\n"
                    f"{prop.get('message', '')}\n\n"
                    f"Actions: {actions_desc}\n"
                    f"⏰ Auto-execute in {auto_min}min\n\n"
                    f"Reply:\n"
                    f'• "approve {prop["proposal_id"]}" to execute now\n'
                    f'• "reject {prop["proposal_id"]}" to cancel\n'
                    f'• Or modify with natural language',
                ))
            except Exception as e:
                log.debug("Telegram proposal send failed: %s", e)

    total = len(all_notifs) + len(new_proposals) + len(auto_executed)
    if total:
        log.info("Proactive: %d notifications, %d proposals, %d auto-executed",
                 len(all_notifs), len(new_proposals), len(auto_executed))

    return {
        "notifications": all_notifs,
        "proposals": new_proposals,
        "auto_executed": auto_executed,
    }


def _auto_execute_due(db, mem: StrategyMemory, workspace_path: str) -> List[Dict[str, Any]]:
    """Execute proposals whose auto-execute time has passed."""
    due = mem.get_auto_execute_due()
    results = []

    for proposal in due:
        try:
            from .strategist import _execute_actions
            action_results = _execute_actions(db, workspace_path, proposal["actions"])
            mem.resolve_proposal(proposal["id"], "executed", resolved_by="auto")
            results.append({
                "proposal_id": proposal["id"],
                "reasoning": proposal["reasoning"],
                "action_results": action_results,
            })
            log.info("Auto-executed proposal %s: %s", proposal["id"], proposal["reasoning"][:60])
        except Exception as e:
            log.error("Auto-execute proposal %s failed: %s", proposal["id"], e)
            mem.resolve_proposal(proposal["id"], "failed", resolved_by="auto")

    return results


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
    workspace_path: str,
    api_token: str, llm_model: str,
) -> List[Dict[str, Any]]:
    """LLM-powered proactive check — generates notifications and proposals."""
    all_content = db.get_all_content()
    if not all_content:
        return []

    # Use rich context from context.py
    from .context import build_agent_context
    state = build_agent_context(db, memory=mem)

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

    prompt = PROACTIVE_PROMPT.format(
        state=state,
        hours_since_scan=f"{hours_since_scan:.0f}",
        hours_since_upload=f"{hours_since_upload:.0f}",
    )

    raw = _call_llm(prompt, api_token, model=llm_model, max_tokens=800)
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
