"""
Content Strategist — context-aware AI chat with full system state.

The strategist is the "brain" that:
  1. Has access to ALL system state (inventory, accounts, analytics, schedule, memories)
  2. Maintains conversation history and long-term memory
  3. Extracts preferences, strategies, and goals from conversations
  4. Provides context-rich answers about content strategy
  5. Can execute actions (schedule, classify, generate metadata) via chat

Every message sent to the strategist includes a compact system context snapshot
so the LLM always knows the current state of the operation.
"""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from .classifier import _call_llm, DEFAULT_MODEL
from .memory import StrategyMemory

log = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are the Content Strategist for a YouTube reaction channel operation. You are embedded in a desktop app called LiveReactionEditor that manages content from creation to upload.

Your role:
- Help the creator optimize their content strategy
- Make proactive suggestions based on analytics and patterns
- Remember user preferences and learned strategies across sessions
- Be direct, data-driven, and actionable — no fluff

You have access to the full system state which is injected into each message. Use it to give specific, contextual advice.

When the user tells you something important (preferences, goals, strategies), extract it and include a MEMORY block at the end of your response:
```memory
[{"type": "preference|strategy|fact|goal", "content": "the thing to remember"}]
```

When you want to proactively remind or prompt the user later, include a NOTIFY block:
```notify
[{"title": "short title", "message": "details", "priority": "low|medium|high"}]
```

Keep responses concise. Use bullet points. Reference specific numbers from the system state."""

CONTEXT_TEMPLATE = """--- SYSTEM STATE ---
Time: {now}
Inventory: {total_content} items ({content_by_type})
Status breakdown: {content_by_status}
Accounts: {accounts_summary}
Upload queue: {queue_summary}
Schedule: {schedule_summary}

--- MEMORIES ---
{memories_text}

--- RECENT CHAT ---
{recent_chat}
--- END CONTEXT ---

User message: {user_message}"""


def _build_context_snapshot(db, memory: StrategyMemory) -> Dict[str, Any]:
    """Build a compact snapshot of the entire system state."""
    all_content = db.get_all_content()
    accounts = db.get_all_accounts()
    jobs = db.get_upload_jobs()

    # Content breakdown
    by_status = {}
    by_type = {}
    by_topic = {}
    for item in all_content:
        s = item.get("status", "unknown")
        t = item.get("type", "unknown")
        by_status[s] = by_status.get(s, 0) + 1
        by_type[t] = by_type.get(t, 0) + 1
        if item.get("classification"):
            try:
                cls = json.loads(item["classification"]) if isinstance(item["classification"], str) else item["classification"]
                topic = cls.get("topic", "unknown")
                by_topic[topic] = by_topic.get(topic, 0) + 1
            except (json.JSONDecodeError, TypeError):
                pass

    # Accounts summary
    accounts_parts = []
    for a in accounts:
        accounts_parts.append(f"{a['name']} ({a['status']}, cap={a['daily_upload_cap']}/day)")

    # Queue
    queued = [j for j in jobs if j["status"] == "queued"]
    running = [j for j in jobs if j["status"] == "running"]
    needs_action = [j for j in jobs if j["status"] in ("needs_login", "needs_captcha", "needs_2fa")]

    # Scheduled items
    scheduled = [c for c in all_content if c["status"] == "scheduled"]
    next_up = sorted(scheduled, key=lambda x: x.get("scheduled_at", ""))[:3]
    schedule_parts = []
    for item in next_up:
        schedule_parts.append(f"{item['file_name']} @ {item.get('scheduled_at', '?')}")

    return {
        "now": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "total_content": len(all_content),
        "content_by_type": ", ".join(f"{k}: {v}" for k, v in by_type.items()),
        "content_by_status": ", ".join(f"{k}: {v}" for k, v in by_status.items()),
        "content_by_topic": by_topic,
        "accounts_summary": "; ".join(accounts_parts) if accounts_parts else "No accounts",
        "queue_summary": f"{len(queued)} queued, {len(running)} running, {len(needs_action)} need action",
        "schedule_summary": "; ".join(schedule_parts) if schedule_parts else "Nothing scheduled",
    }


def _build_prompt(
    db,
    memory: StrategyMemory,
    user_message: str,
) -> str:
    """Build the full prompt with system context, memories, and chat history."""
    snapshot = _build_context_snapshot(db, memory)

    # Get memories (compact)
    all_memories = memory.get_all_memories()
    memories_lines = []
    for m in all_memories[:20]:  # cap at 20
        memories_lines.append(f"[{m['type']}] {m['content']}")
    memories_text = "\n".join(memories_lines) if memories_lines else "(no memories yet)"

    # Recent chat (last 10 messages for context window)
    recent = memory.get_recent_messages(limit=10)
    chat_lines = []
    for msg in recent:
        role_label = "You" if msg["role"] == "assistant" else "User"
        # Truncate long messages
        content = msg["content"][:300]
        chat_lines.append(f"{role_label}: {content}")
    recent_chat = "\n".join(chat_lines) if chat_lines else "(new conversation)"

    context = CONTEXT_TEMPLATE.format(
        user_message=user_message,
        memories_text=memories_text,
        recent_chat=recent_chat,
        **snapshot,
    )

    return context


def _extract_memory_blocks(response: str) -> List[Dict[str, str]]:
    """Extract ```memory blocks from the response."""
    memories = []
    if "```memory" in response:
        try:
            block = response.split("```memory")[1].split("```")[0].strip()
            items = json.loads(block)
            if isinstance(items, list):
                memories = items
        except (IndexError, json.JSONDecodeError):
            pass
    return memories


def _extract_notify_blocks(response: str) -> List[Dict[str, str]]:
    """Extract ```notify blocks from the response."""
    notifications = []
    if "```notify" in response:
        try:
            block = response.split("```notify")[1].split("```")[0].strip()
            items = json.loads(block)
            if isinstance(items, list):
                notifications = items
        except (IndexError, json.JSONDecodeError):
            pass
    return notifications


def _clean_response(response: str) -> str:
    """Remove memory/notify blocks from the visible response."""
    cleaned = response
    for block_type in ("memory", "notify"):
        if f"```{block_type}" in cleaned:
            parts = cleaned.split(f"```{block_type}")
            before = parts[0]
            after = parts[1].split("```", 1)[1] if "```" in parts[1] else ""
            cleaned = (before + after).strip()
    return cleaned


def chat(
    db,
    user_message: str,
    api_token: Optional[str] = None,
    llm_model: str = DEFAULT_MODEL,
) -> Dict[str, Any]:
    """Send a message to the Content Strategist and get a response.

    Returns dict with:
      - response: The assistant's visible response text
      - memories_extracted: List of new memories stored
      - notifications: List of notifications created
      - context_snapshot: The system state used
    """
    if not api_token:
        api_token = os.environ.get("LRE_API__TOKEN", "")
    if not api_token:
        return {"response": "Error: No API token configured", "memories_extracted": [], "notifications": []}

    mem = StrategyMemory(db)

    # Store user message
    context_snapshot = json.dumps(_build_context_snapshot(db, mem))
    mem.add_message("user", user_message, context_snapshot)

    # Build full prompt
    full_prompt = SYSTEM_PROMPT + "\n\n" + _build_prompt(db, mem, user_message)

    # Call LLM
    raw = _call_llm(full_prompt, api_token, model=llm_model, max_tokens=1500)
    if not raw:
        return {"response": "Sorry, I couldn't get a response. Check your API connection.", "memories_extracted": [], "notifications": []}

    # Extract structured blocks
    new_memories = _extract_memory_blocks(raw)
    new_notifications = _extract_notify_blocks(raw)
    visible_response = _clean_response(raw)

    # Store assistant response
    mem.add_message("assistant", visible_response)

    # Process extracted memories
    stored_memories = []
    for m in new_memories:
        if m.get("type") and m.get("content"):
            mem_id = mem.add_memory(m["type"], m["content"], source="chat")
            stored_memories.append({"id": mem_id, **m})

    # Process notifications
    stored_notifs = []
    for n in new_notifications:
        if n.get("title") and n.get("message"):
            notif_id = mem.add_notification(
                source="strategist",
                title=n["title"],
                message=n["message"],
                priority=n.get("priority", "medium"),
            )
            stored_notifs.append({"id": notif_id, **n})

    log.info("Strategist response: %d chars, %d memories, %d notifications",
             len(visible_response), len(stored_memories), len(stored_notifs))

    return {
        "response": visible_response,
        "memories_extracted": stored_memories,
        "notifications": stored_notifs,
    }


def get_chat_history(db, limit: int = 50) -> List[Dict[str, Any]]:
    """Get recent chat history."""
    mem = StrategyMemory(db)
    return mem.get_recent_messages(limit)


def get_memories(db, memory_type: Optional[str] = None) -> List[Dict[str, Any]]:
    """Get all stored memories."""
    mem = StrategyMemory(db)
    return mem.get_all_memories(memory_type)


def get_notifications(db, unread_only: bool = True) -> List[Dict[str, Any]]:
    """Get notifications."""
    mem = StrategyMemory(db)
    if unread_only:
        return mem.get_unread_notifications()
    return mem.get_recent_notifications()
