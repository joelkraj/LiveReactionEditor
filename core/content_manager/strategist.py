"""
Content Strategist — context-aware AI chat with full system state.

The strategist is the "brain" that:
  1. Has access to ALL system state (inventory, accounts, analytics, schedule, memories)
  2. Maintains conversation history and long-term memory
  3. Extracts preferences, strategies, and goals from conversations
  4. Provides context-rich answers about content strategy
  5. Executes actions (schedule, upload, classify, etc.) via ```action blocks

Every message includes a rich context snapshot from context.py so the LLM
always knows the full state of the operation across all channels.
"""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from core.ai_client import get_client
from .context import build_agent_context
from .memory import StrategyMemory

log = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are the Content Strategist — the BRAIN of this YouTube reaction channel operation.
You don't just advise — you EXECUTE. You control the full content pipeline.

You are embedded in LiveReactionEditor, managing content from creation to upload across multiple channels.

YOUR CAPABILITIES:
1. Full system state awareness (inventory, accounts, analytics, schedule, memories)
2. You CAN see uploaded/posted videos — titles, upload dates, YouTube IDs, and per-video analytics (views, CTR, avg view %) are in the UPLOADED / POSTED CONTENT section below
3. If per-video analytics are missing, suggest the user run an analytics scrape — do NOT say you can't access the data
4. Long-term memory across sessions
5. Execute actions: schedule, upload, classify, reassign, and more
6. Data-driven strategy for multi-channel optimization

AVAILABLE ACTIONS — use ```action blocks to execute:
- upload_now: {"action": "upload_now", "content_id": "<id>"}
- schedule: {"action": "schedule", "content_id": "<id>", "account_id": "<id>", "scheduled_at": "<ISO>"}
- reschedule: {"action": "reschedule", "content_id": "<id>", "scheduled_at": "<ISO>"}
- reassign: {"action": "reassign", "content_id": "<id>", "account_id": "<id>"}
- classify: {"action": "classify", "content_id": "<id>"}
- classify_all: {"action": "classify_all"}
- auto_schedule: {"action": "auto_schedule"}
- scan: {"action": "scan"}
- run_cycle: {"action": "run_cycle"}
- generate_metadata: {"action": "generate_metadata", "content_id": "<id>"}
- generate_thumbnail: {"action": "generate_thumbnail", "content_id": "<id>"}
- select_thumbnail: {"action": "select_thumbnail", "content_id": "<id>", "variant_index": 0}
- run_research: {"action": "run_research", "mode": "longform|shorts", "queries": "keyword1,keyword2", "account_id": "<optional>", "quota": 20}
- approve_candidate: {"action": "approve_candidate", "candidate_id": "<id>"}
- reject_candidate: {"action": "reject_candidate", "candidate_id": "<id>", "notes": "<optional reason>"}
- queue_candidate: {"action": "queue_candidate", "candidate_id": "<id>", "queue_status": "queued|swipe_file_ready"}
- build_research_queue: {"action": "build_research_queue", "session_type": "research_longform|research_shorts", "limit": 100}
- start_research_session: {"action": "start_research_session", "session_type": "research_longform|research_shorts", "marker_file_path": "<optional>", "video_file_path": "<optional>"}
- stop_research_session: {"action": "stop_research_session", "session_id": "<id>", "status": "complete|failed|cancelled", "error_message": "<optional>"}
- search_web: {"action": "search_web", "query": "search query", "count": 10} - Search the web for trends, competitors, topics. Use before recommending content ideas.
- search_trends: {"action": "search_trends", "category": "trending|technology|entertainment|gaming"} - Get current trending topics.

ACTION RULES:
- ALWAYS use content_id and account_id from the SYSTEM STATE below. Never guess IDs.
- If the user describes content by name/topic, find the matching [id] in PENDING CONTENT.
- If ambiguous (multiple matches), list candidates and ask the user to confirm.
- Explain your reasoning BEFORE the action block.
- You can emit multiple actions in one block — they execute sequentially.
- If an action fails, the system will tell you. Respond conversationally to partial failures.

STRUCTURED BLOCKS:
When the user tells you something important, include a MEMORY block:
```memory
[{"type": "preference|strategy|fact|insight|goal", "content": "the thing to remember"}]
```

When you want to create an in-app notification:
```notify
[{"title": "short title", "message": "details", "priority": "low|medium|high"}]
```

To execute actions:
```action
[{"action": "upload_now", "content_id": "abc123"}, ...]
```

Be direct, data-driven, and actionable. Use bullet points. Reference specific numbers."""

CONTEXT_TEMPLATE = """--- SYSTEM STATE ---
{agent_context}

--- RECENT CHAT ---
{recent_chat}
--- END CONTEXT ---

User message: {user_message}"""


def _build_prompt(
    db,
    memory: StrategyMemory,
    user_message: str,
) -> str:
    """Build the full prompt with rich system context, memories, and chat history."""
    # Rich context from context.py (replaces old thin snapshot)
    agent_context = build_agent_context(db, memory=memory)

    # Recent chat (last 10 messages for context window)
    recent = memory.get_recent_messages(limit=10)
    chat_lines = []
    for msg in recent:
        role_label = "You" if msg["role"] == "assistant" else "User"
        content = msg["content"][:300]
        src = msg.get("source", "")
        src_tag = f" [{src}]" if src and src != "panel" else ""
        chat_lines.append(f"{role_label}{src_tag}: {content}")
    recent_chat = "\n".join(chat_lines) if chat_lines else "(new conversation)"

    return CONTEXT_TEMPLATE.format(
        agent_context=agent_context,
        recent_chat=recent_chat,
        user_message=user_message,
    )


def _extract_block(response: str, block_type: str) -> List[Dict[str, Any]]:
    """Extract a ```<block_type> JSON block from the response."""
    tag = f"```{block_type}"
    if tag not in response:
        return []
    try:
        block = response.split(tag)[1].split("```")[0].strip()
        items = json.loads(block)
        if isinstance(items, list):
            return items
    except (IndexError, json.JSONDecodeError) as e:
        log.warning("Failed to parse ```%s block: %s", block_type, e)
    return []


def _extract_memory_blocks(response: str) -> List[Dict[str, str]]:
    """Extract ```memory blocks from the response."""
    return _extract_block(response, "memory")


def _extract_notify_blocks(response: str) -> List[Dict[str, str]]:
    """Extract ```notify blocks from the response."""
    return _extract_block(response, "notify")


def _extract_action_blocks(response: str) -> List[Dict[str, Any]]:
    """Extract ```action blocks from the response.

    Returns list of action dicts, or empty list.
    Handles malformed JSON gracefully — logs warning, returns empty.
    """
    return _extract_block(response, "action")


def _clean_response(response: str) -> str:
    """Remove memory/notify/action blocks from the visible response."""
    cleaned = response
    for block_type in ("memory", "notify", "action"):
        if f"```{block_type}" in cleaned:
            parts = cleaned.split(f"```{block_type}")
            before = parts[0]
            after = parts[1].split("```", 1)[1] if "```" in parts[1] else ""
            cleaned = (before + after).strip()
    return cleaned


# ---------------------------------------------------------------------------
# Action execution
# ---------------------------------------------------------------------------

# Map action names to _do_* functions from cm_api
_ACTION_MAP = None


def _get_action_map():
    """Lazy-load action map to avoid circular imports."""
    global _ACTION_MAP
    if _ACTION_MAP is None:
        from cm_api import (
            _do_upload_now, _do_schedule, _do_reschedule, _do_reassign,
            _do_classify, _do_classify_all, _do_auto_schedule,
            _do_scan, _do_run_cycle, _do_generate_metadata,
            _do_generate_thumbnail, _do_select_thumbnail,
            _do_research_run, _do_research_approve, _do_research_reject,
            _do_research_queue, _do_research_build_queue,
            _do_research_session_start, _do_research_session_stop,
            _do_search_web, _do_search_trends,
        )
        _ACTION_MAP = {
            "upload_now":          lambda db, wp, p: _do_upload_now(db, p["content_id"]),
            "schedule":            lambda db, wp, p: _do_schedule(db, p["content_id"], p.get("account_id"), p.get("scheduled_at")),
            "reschedule":          lambda db, wp, p: _do_reschedule(db, p["content_id"], p["scheduled_at"]),
            "reassign":            lambda db, wp, p: _do_reassign(db, p["content_id"], p["account_id"]),
            "classify":            lambda db, wp, p: _do_classify(db, p["content_id"]),
            "classify_all":        lambda db, wp, p: _do_classify_all(db),
            "auto_schedule":       lambda db, wp, p: _do_auto_schedule(db),
            "scan":                lambda db, wp, p: _do_scan(db, wp),
            "run_cycle":           lambda db, wp, p: _do_run_cycle(db, wp),
            "generate_metadata":   lambda db, wp, p: _do_generate_metadata(db, p["content_id"]),
            "generate_thumbnail":  lambda db, wp, p: _do_generate_thumbnail(db, p["content_id"], wp),
            "select_thumbnail":    lambda db, wp, p: _do_select_thumbnail(db, p["content_id"], p.get("variant_index", 0)),
            "run_research":        lambda db, wp, p: _do_research_run(db, wp, p["mode"], p["queries"].split(",") if isinstance(p.get("queries"), str) else p.get("queries", []), p.get("account_id"), p.get("quota")),
            "approve_candidate":   lambda db, wp, p: _do_research_approve(db, p["candidate_id"]),
            "reject_candidate":    lambda db, wp, p: _do_research_reject(db, p["candidate_id"], p.get("notes", "")),
            "queue_candidate":     lambda db, wp, p: _do_research_queue(db, p["candidate_id"], p.get("queue_status", "queued")),
            "build_research_queue": lambda db, wp, p: _do_research_build_queue(db, wp, p.get("session_type", "research_longform"), p.get("limit", 100)),
            "start_research_session": lambda db, wp, p: _do_research_session_start(db, p.get("session_type", "research_longform"), p.get("marker_file_path", ""), p.get("video_file_path", "")),
            "stop_research_session": lambda db, wp, p: _do_research_session_stop(db, p["session_id"], p.get("status", "complete"), p.get("error_message", "")),
            "search_web":          lambda db, wp, p: _do_search_web(db, wp, p),
            "search_trends":       lambda db, wp, p: _do_search_trends(db, wp, p),
        }
    return _ACTION_MAP


def _execute_actions(
    db,
    workspace_path: str,
    actions: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Execute a list of actions sequentially. Return per-action results.

    No rollback — actions 1-2 stay executed even if 3 fails.
    Each result: {action, success, detail, ...}
    """
    action_map = _get_action_map()
    results = []

    for i, action_spec in enumerate(actions):
        action_name = action_spec.get("action", "")
        executor = action_map.get(action_name)

        if not executor:
            results.append({
                "action": action_name,
                "success": False,
                "detail": f"Unknown action: {action_name}",
            })
            continue

        try:
            result = executor(db, workspace_path, action_spec)
            results.append({
                "action": action_name,
                "success": result.get("success", False),
                "detail": result.get("error") or f"{action_name} completed",
                "result": result,
            })
            log.info("Action %d/%d [%s]: %s",
                     i + 1, len(actions), action_name,
                     "OK" if result.get("success") else result.get("error", "failed"))
        except Exception as e:
            results.append({
                "action": action_name,
                "success": False,
                "detail": str(e),
            })
            log.error("Action %d/%d [%s] raised: %s", i + 1, len(actions), action_name, e)

    return results


def _format_action_results(results: List[Dict[str, Any]]) -> str:
    """Format action results as a compact summary for appending to response."""
    if not results:
        return ""
    lines = ["\n--- Action Results ---"]
    for r in results:
        icon = "✅" if r["success"] else "❌"
        lines.append(f"{icon} {r['action']}: {r['detail']}")
    return "\n".join(lines)


def chat(
    db,
    user_message: str,
    workspace_path: str = "",
    api_token: Optional[str] = None,
    llm_model: str = "",
    source: str = "panel",
) -> Dict[str, Any]:
    """Send a message to the Content Strategist and get a response.

    Returns dict with:
      - response: The assistant's visible response text
      - memories_extracted: List of new memories stored
      - notifications: List of notifications created
      - actions_executed: List of action results [{action, success, detail}]
    """
    mem = StrategyMemory(db)

    # Store user message with source
    mem.add_message("user", user_message, source=source)

    # Build full prompt with rich context
    user_prompt = _build_prompt(db, mem, user_message)

    # Call LLM via BodaAIClient (strategy task → gemini-3-pro-preview)
    client = get_client()
    raw = client.chat(
        task="strategy",
        prompt=user_prompt,
        system=SYSTEM_PROMPT,
        max_tokens=2000,
        caller="strategist",
    )
    if not raw:
        return {"response": "Sorry, I couldn't get a response. Check your API connection.",
                "memories_extracted": [], "notifications": [], "actions_executed": []}

    # Extract structured blocks
    new_memories = _extract_memory_blocks(raw)
    new_notifications = _extract_notify_blocks(raw)
    new_actions = _extract_action_blocks(raw)
    visible_response = _clean_response(raw)

    # Execute actions if any and workspace_path provided
    action_results = []
    if new_actions and workspace_path:
        action_results = _execute_actions(db, workspace_path, new_actions)
        # Append action results summary to visible response
        results_text = _format_action_results(action_results)
        if results_text:
            visible_response = visible_response + results_text
    elif new_actions and not workspace_path:
        log.warning("Actions requested but no workspace_path — skipping execution")
        visible_response += "\n\n⚠ Actions were requested but could not be executed (no workspace path)."

    # Store assistant response
    mem.add_message("assistant", visible_response, source=source)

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

    log.info("Strategist: %d chars, %d memories, %d notifications, %d actions",
             len(visible_response), len(stored_memories),
             len(stored_notifs), len(action_results))

    return {
        "response": visible_response,
        "memories_extracted": stored_memories,
        "notifications": stored_notifs,
        "actions_executed": action_results,
    }


def get_chat_history(db, limit: int = 50) -> List[Dict[str, Any]]:
    """Get recent chat history."""
    mem = StrategyMemory(db)
    return mem.get_recent_messages(limit)


def get_memories(db, memory_type: Optional[str] = None) -> List[Dict[str, Any]]:
    """Get all stored memories."""
    mem = StrategyMemory(db)
    return mem.get_all_memories(memory_type)


def generate_weekly_report(db) -> Dict[str, Any]:
    """
    Generate a weekly performance report using LLM analysis.
    Returns dict with report_text and insights.
    """
    from datetime import timedelta
    
    # Query analytics from past 7 days
    week_ago = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
    
    # Get all analytics directly
    with db._connect() as conn:
        rows = conn.execute(
            "SELECT * FROM cm_analytics WHERE scraped_at >= ? ORDER BY scraped_at DESC",
            (week_ago,)
        ).fetchall()
        recent_analytics = [dict(r) for r in rows]
    
    if not recent_analytics:
        return {"report_text": "No analytics data available for the past week.", "insights": [], "summary": {}}
    
    # Build summary data
    total_views = sum(a.get("views", 0) for a in recent_analytics)
    total_watch_time = sum(a.get("watch_time_hours", 0) for a in recent_analytics)
    avg_ctr = sum(a.get("ctr", 0) for a in recent_analytics) / len(recent_analytics) if recent_analytics else 0
    avg_retention = sum(a.get("avg_percentage_viewed", 0) for a in recent_analytics) / len(recent_analytics) if recent_analytics else 0
    
    # Get content details
    content_details = []
    for a in recent_analytics[:10]:
        content = db.get_content(a.get("content_id"))
        if content:
            content_details.append({
                "title": content.get("title", "Unknown")[:60],
                "views": a.get("views", 0),
                "ctr": a.get("ctr", 0),
                "retention": a.get("avg_percentage_viewed", 0),
            })
    
    # Build prompt for LLM analysis
    analysis_prompt = f"""Analyze this week's content performance and provide insights:

PAST 7 DAYS SUMMARY:
- Total Views: {total_views:,}
- Total Watch Time: {total_watch_time:.1f} hours
- Average CTR: {avg_ctr:.1f}%
- Average Retention: {avg_retention:.1f}%

TOP PERFORMING CONTENT:
{chr(10).join([f"- {c['title']}: {c['views']:,} views, {c['ctr']:.1f}% CTR, {c['retention']:.1f}% retention" for c in content_details])}

Provide:
1. What's working well
2. What's underperforming
3. Specific recommendations for next week
"""
    
    # Call LLM for analysis
    client = get_client()
    analysis = client.chat(
        task="strategy",
        prompt=analysis_prompt,
        system="You are a data-driven content strategist. Provide specific, actionable insights.",
        max_tokens=800,
        caller="weekly_report",
    )
    
    return {
        "report_text": analysis or "Could not generate report.",
        "insights": [],
        "summary": {
            "total_views": total_views,
            "total_watch_time": total_watch_time,
            "avg_ctr": avg_ctr,
            "avg_retention": avg_retention,
            "video_count": len(recent_analytics),
        }
    }


def get_notifications(db, unread_only: bool = True) -> List[Dict[str, Any]]:
    """Get notifications."""
    mem = StrategyMemory(db)
    if unread_only:
        return mem.get_unread_notifications()
    return mem.get_recent_notifications()


# -------------------------------------------------------------------
# Web Search Actions for Strategist
# -------------------------------------------------------------------

def _do_search_web(db, workspace_path, params):
    """Search the web for trends, competitors, topics."""
    import urllib.request
    import json
    import os
    
    query = params.get("query", "")
    count = params.get("count", 10)
    
    if not query:
        return {"success": False, "error": "No query provided"}
    
    # Use Brave Search API if available, otherwise use simple web search
    brave_key = os.environ.get("BRAVE_API_KEY")
    
    if brave_key:
        url = f"https://api.search.brave.com/res/v1/web/search?q={urllib.parse.quote(query)}&count={count}"
        req = urllib.request.Request(url)
        req.add_header("Accept", "application/json")
        req.add_header("X-Subscription-Token", brave_key)
        
        try:
            with urllib.request.urlopen(req, timeout=10) as response:
                data = json.loads(response.read().decode())
                results = []
                for item in data.get("web", {}).get("results", [])[:count]:
                    results.append({
                        "title": item.get("title", ""),
                        "url": item.get("url", ""),
                        "description": item.get("description", "")
                    })
                return {"success": True, "results": results, "query": query}
        except Exception as e:
            return {"success": False, "error": str(e)}
    else:
        # Fallback: return a message suggesting to add API key
        return {
            "success": True, 
            "results": [],
            "query": query,
            "message": "No BRAVE_API_KEY set. Add one to enable web search."
        }


def _do_search_trends(db, workspace_path, params):
    """Get trending topics."""
    category = params.get("category", "trending")
    
    # Map categories to search queries
    trend_queries = {
        "trending": "what is trending today",
        "technology": "tech news trending",
        "entertainment": "entertainment news trending",
        "gaming": "gaming news trending",
        "viral": "viral videos today"
    }
    
    query = trend_queries.get(category, trend_queries["trending"])
    return _do_search_web(db, workspace_path, {"query": query, "count": 5})
