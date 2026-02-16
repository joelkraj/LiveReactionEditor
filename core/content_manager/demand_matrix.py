"""
Demand Matrix — Strategist-driven research order generator.

Uses the full agent context (channels, analytics, topic performance, memories)
to produce JSON demand orders that drive the Apify research pipeline.

Each demand order specifies:
  - target account/channel
  - topic + keywords to search
  - priority level
  - mode (longform or shorts)

Trigger: nightly cron (via proactive.py) or on-demand via Telegram/CLI.
"""

import json
import logging
from typing import Any, Dict, List, Optional

from core.ai_client import get_client
from .context import build_agent_context
from .memory import StrategyMemory

log = logging.getLogger(__name__)

DEMAND_PROMPT = """You are the Content Strategist for a YouTube reaction channel operation.
Your task: generate RESEARCH DEMAND ORDERS — what content should we look for next.

Analyze the system state below (channels, analytics, topic performance, recent uploads, schedule gaps) and produce demand orders.

For each channel, consider:
1. What topic gaps exist? (topics with high performance but few recent uploads)
2. What's trending RIGHT NOW that fits the channel's niche?
3. What content type is needed? (longform reactions vs shorts)
4. How urgent is the need? (empty schedule = high priority)

Return ONLY valid JSON array (no markdown, no code fences):
[
  {{
    "account_id": "<from system state>",
    "channel_name": "<channel name>",
    "mode": "longform|shorts",
    "pillar": "drama|tech|finance|absurdity|general",
    "topic": "<specific topic/niche>",
    "keywords": ["keyword1", "keyword2", "keyword3"],
    "priority": "high|medium|low",
    "reasoning": "<1 sentence why>"
  }}
]

Rules:
- Generate 1-4 orders per channel (more for channels with empty schedules).
- "pillar" determines recency strictness:
  * drama: Very recent (72h) - news, beefs, drama.
  * tech/finance: Recent (7 days) - gadget releases, market news.
  * absurdity: Evergreen/Weird (14 days) - cringe, timeless weirdness.
  * general: Standard (7 days).
- Use account_id from the SYSTEM STATE below. Never guess IDs.
- Keywords should be YouTube/TikTok search-friendly (2-4 words each, 3-5 keywords per order).
- For shorts mode: keywords should target viral/trending content.
- For longform mode: keywords should target 4-12 min source videos.
- If a channel has strong topic performance data, lean into what works.
- If no analytics yet, use the channel name and allowed topics to guess.
- Empty array is acceptable if all channels are well-stocked.

--- SYSTEM STATE ---
{state}

--- RECENT RESEARCH ---
{recent_research}"""


def generate_demand_matrix(
    db,
    mode: Optional[str] = None,
    account_id: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Generate demand orders using the Strategist LLM.

    Args:
        db: CMDatabase instance
        mode: Optional filter — only generate for 'longform' or 'shorts'
        account_id: Optional filter — only generate for one channel

    Returns:
        List of demand order dicts.
    """
    mem = StrategyMemory(db)

    # Build rich context
    state = build_agent_context(db, memory=mem)

    # Recent research summary (last 5 runs)
    recent_runs = db.list_research_runs(limit=5)
    recent_lines = []
    for run in recent_runs:
        recent_lines.append(
            f"- {run.get('mode', '?')} run ({run['id'][:8]}): "
            f"{run.get('candidates_found', 0)} found, "
            f"queries={run.get('query_terms', '?')}, "
            f"status={run.get('status', '?')}, "
            f"{run.get('started_at', '?')[:16]}"
        )

    # Recent candidate topics (to avoid repeats)
    recent_candidates = db.list_research_candidates(limit=30)
    if recent_candidates:
        topics_seen = set()
        for c in recent_candidates:
            title = c.get("source_title", "")
            if title:
                topics_seen.add(title[:50])
        if topics_seen:
            recent_lines.append(f"\nRecent candidate titles (avoid duplicates):")
            for t in list(topics_seen)[:10]:
                recent_lines.append(f'  - "{t}"')

    recent_research = "\n".join(recent_lines) if recent_lines else "(no prior research runs)"

    prompt = DEMAND_PROMPT.format(
        state=state,
        recent_research=recent_research,
    )

    # Call LLM
    client = get_client()
    raw = client.chat(
        task="strategy",
        prompt=prompt,
        max_tokens=1500,
        caller="demand_matrix",
    )
    if not raw:
        log.warning("Demand matrix: LLM returned empty response")
        return []

    # Parse JSON
    text = raw.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        lines = [l for l in lines if not l.strip().startswith("```")]
        text = "\n".join(lines).strip()

    try:
        orders = json.loads(text)
        if not isinstance(orders, list):
            log.warning("Demand matrix: expected list, got %s", type(orders).__name__)
            return []
    except json.JSONDecodeError as e:
        log.warning("Demand matrix: JSON parse failed: %s", e)
        log.debug("Raw response: %s", text[:500])
        return []

    # Validate and filter
    valid_orders = []
    for order in orders:
        if not order.get("keywords") or not order.get("mode"):
            continue

        # Apply mode filter
        if mode and order.get("mode") != mode:
            continue

        # Apply account filter
        if account_id and order.get("account_id") != account_id:
            continue

        # Normalize
        order.setdefault("priority", "medium")
        order.setdefault("channel_name", "")
        order.setdefault("topic", "")
        order.setdefault("reasoning", "")

        # Ensure keywords is a list of strings
        if isinstance(order["keywords"], str):
            order["keywords"] = [k.strip() for k in order["keywords"].split(",")]

        valid_orders.append(order)

    log.info("Demand matrix generated %d orders (filtered from %d)",
             len(valid_orders), len(orders))
    return valid_orders


def execute_demand_matrix(
    db,
    workspace_path: str = "",
    mode: Optional[str] = None,
    account_id: Optional[str] = None,
    dry_run: bool = False,
) -> Dict[str, Any]:
    """Generate demand orders AND execute research runs for each.

    This is the full pipeline trigger: Demand Matrix → Apify → Outlier Math → DB.

    Args:
        db: CMDatabase instance
        workspace_path: Workspace path
        mode: Optional filter
        account_id: Optional filter
        dry_run: If True, generate orders but don't execute research runs

    Returns:
        Summary dict with orders and run results.
    """
    import asyncio
    from .research_agent import ResearchAgent
    from .apify_adapter import ApifyAdapter

    orders = generate_demand_matrix(db, mode=mode, account_id=account_id)
    if not orders:
        return {"success": True, "orders": [], "runs": [], "note": "No demand orders generated"}

    if dry_run:
        return {"success": True, "orders": orders, "runs": [], "dry_run": True}

    # Execute research runs
    apify = ApifyAdapter()
    agent = ResearchAgent(db, apify=apify)
    run_results = []

    for order in orders:
        order_mode = order["mode"]
        keywords = order["keywords"]
        target_account = order.get("account_id")

        try:
            if order_mode == "longform":
                # Determine recency based on pillar
                pillar = order.get("pillar", "general").lower()
                # Import PILLAR_CONFIGS or define locally
                # PILLAR_CONFIGS = {"drama": 72, "tech": 168, "finance": 168, "absurdity": 336}
                max_age = 168 # default
                if pillar == "drama": max_age = 72
                elif pillar == "absurdity": max_age = 336
                
                result = asyncio.run(
                    agent.run_longform(
                        keywords, 
                        account_id=target_account,
                        pillar=pillar,
                        max_age_hours=max_age 
                    )
                )
            elif order_mode == "shorts":
                result = asyncio.run(
                    agent.run_shorts(keywords, account_id=target_account)
                )
            else:
                result = {"error": f"Unknown mode: {order_mode}"}

            run_results.append({
                "order": order,
                "result": result,
            })
        except Exception as e:
            log.error("Research run for order %s failed: %s", order.get("topic"), e)
            run_results.append({
                "order": order,
                "result": {"error": str(e)},
            })

    total_stored = sum(
        r["result"].get("stored", 0)
        for r in run_results
        if "error" not in r["result"]
    )

    log.info("Demand matrix execution: %d orders → %d runs → %d candidates stored",
             len(orders), len(run_results), total_stored)

    return {
        "success": True,
        "orders": orders,
        "runs": run_results,
        "total_candidates_stored": total_stored,
    }
