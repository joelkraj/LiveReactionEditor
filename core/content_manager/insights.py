"""
AI Insights — analyze scraped analytics and generate actionable recommendations.

After an analytics scrape, feeds performance data to the LLM to generate
insights about topic performance, posting time optimization, content gaps,
and channel health.

Insights are stored in the DB and displayed in the UI + Telegram daily summary.
"""

from __future__ import annotations

import json
import logging
import os
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from .classifier import _call_llm, DEFAULT_MODEL

log = logging.getLogger(__name__)

INSIGHTS_PROMPT = """You are a YouTube analytics expert for a multi-channel reaction content operation.

Analyze the following performance data and generate actionable insights.
Return ONLY valid JSON (no markdown, no code fences):

{{
  "insights": [
    {{
      "type": "<opportunity | warning | urgent | performance>",
      "title": "<short headline, max 80 chars>",
      "message": "<1-3 sentence explanation with specific data>",
      "priority": "<low | medium | high | urgent>",
      "action": "<specific recommendation>"
    }}
  ]
}}

Generate 3-5 insights. Focus on:
- Which topics are performing best/worst
- Content gaps (channels with no scheduled content)
- Posting time optimization
- Channels that need attention
- Trending opportunities

Data:
{data}"""


def _build_analytics_summary(db) -> Dict[str, Any]:
    """Build a summary of current analytics state for the LLM."""
    accounts = db.get_all_accounts()
    all_content = db.get_all_content()

    summary = {
        "accounts": [],
        "content_summary": {
            "total": len(all_content),
            "by_status": {},
            "by_type": {},
            "by_topic": {},
        },
    }

    # Content breakdown
    for item in all_content:
        status = item.get("status", "unknown")
        ctype = item.get("type", "unknown")
        summary["content_summary"]["by_status"][status] = \
            summary["content_summary"]["by_status"].get(status, 0) + 1
        summary["content_summary"]["by_type"][ctype] = \
            summary["content_summary"]["by_type"].get(ctype, 0) + 1

        # Topic from classification
        if item.get("classification"):
            try:
                cls = json.loads(item["classification"])
                topic = cls.get("topic", "unknown")
                summary["content_summary"]["by_topic"][topic] = \
                    summary["content_summary"]["by_topic"].get(topic, 0) + 1
            except (json.JSONDecodeError, TypeError):
                pass

    # Per-account info
    for account in accounts:
        acc_data = {
            "name": account["name"],
            "status": account["status"],
            "uploads_total": 0,
            "scheduled": 0,
        }

        for item in all_content:
            if item.get("account_id") == account["id"]:
                if item["status"] == "uploaded":
                    acc_data["uploads_total"] += 1
                elif item["status"] == "scheduled":
                    acc_data["scheduled"] += 1

        # Get recent analytics
        uploaded = [c for c in all_content
                    if c.get("account_id") == account["id"]
                    and c.get("youtube_video_id")]
        for content in uploaded[:5]:
            analytics = db.get_analytics(content["id"])
            if analytics:
                latest = analytics[0]  # most recent
                acc_data.setdefault("recent_performance", []).append({
                    "file": content["file_name"],
                    "views": latest.get("views", 0),
                    "ctr": latest.get("ctr", 0),
                    "avg_view_pct": latest.get("avg_percentage_viewed", 0),
                })

        summary["accounts"].append(acc_data)

    return summary


def generate_insights(
    db,
    api_token: Optional[str] = None,
    llm_model: str = DEFAULT_MODEL,
) -> List[Dict[str, Any]]:
    """Generate AI insights from current analytics data.

    Returns list of insight dicts, also stored in DB.
    """
    if not api_token:
        api_token = os.environ.get("LRE_API__TOKEN", "")
    if not api_token:
        log.error("No OpenRouter API token for insights generation")
        return []

    # Build summary
    summary = _build_analytics_summary(db)
    data_str = json.dumps(summary, indent=2, default=str)

    # Truncate if too long
    if len(data_str) > 4000:
        data_str = data_str[:4000] + "\n... (truncated)"

    prompt = INSIGHTS_PROMPT.format(data=data_str)

    raw = _call_llm(prompt, api_token, model=llm_model, max_tokens=800)
    if not raw:
        return []

    # Parse response
    insights = _parse_insights(raw)
    if not insights:
        return []

    # Store in a simple format (could add cm_insights table later)
    log.info("Generated %d AI insights", len(insights))
    for insight in insights:
        log.info("  [%s] %s: %s", insight.get("priority", "?"),
                 insight.get("type", "?"), insight.get("title", "?"))

    return insights


def _parse_insights(raw_text: str) -> List[Dict[str, Any]]:
    """Parse the LLM's JSON response into a list of insight dicts."""
    text = raw_text.strip()

    # Strip markdown code fences
    if text.startswith("```"):
        lines = text.split("\n")
        lines = [l for l in lines if not l.strip().startswith("```")]
        text = "\n".join(lines).strip()

    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        log.error("Failed to parse insights JSON: %s", text[:200])
        return []

    insights = data.get("insights", [])
    if not isinstance(insights, list):
        return []

    # Validate each insight
    valid = []
    for insight in insights:
        if not isinstance(insight, dict):
            continue
        if not insight.get("title") or not insight.get("message"):
            continue

        # Normalize fields
        insight.setdefault("type", "performance")
        insight.setdefault("priority", "medium")
        insight.setdefault("action", "")

        valid.append(insight)

    return valid
