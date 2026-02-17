"""
Centralized Agent Context Builder — feeds ALL DB metrics to the agent.

Produces a compact, token-efficient text document with:
  - Operation snapshot (pipeline status)
  - Per-channel profiles (analytics, capacity, schedule rules, recent uploads)
  - Topic × channel performance matrix
  - Pending content with classification details
  - Active proposals
  - Long-term memories

Used by: strategist.py, insights.py, proactive.py
"""

from __future__ import annotations

import json
import logging
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

log = logging.getLogger(__name__)


def build_agent_context(
    db,
    memory=None,
    include_pending: bool = True,
    include_matrix: bool = True,
    max_recent: int = 5,
) -> str:
    """Build the full agent context document from all DB metrics.

    Args:
        db: CMDatabase instance
        memory: StrategyMemory instance (optional, for memories section)
        include_pending: Include pending content listing
        include_matrix: Include topic×channel performance matrix
        max_recent: Max recent uploads to show per channel

    Returns:
        Compact text document for LLM context injection.
    """
    sections: List[str] = []

    # --- Operation Snapshot ---
    sections.append(_build_operation_snapshot(db))

    # --- Per-Channel Profiles ---
    accounts = db.get_all_accounts()
    video_analytics = db.get_video_analytics_by_account()

    for account in accounts:
        sections.append(
            _build_channel_profile(db, account, video_analytics.get(account["id"], []), max_recent)
        )

    # --- Topic × Channel Matrix ---
    if include_matrix and len(accounts) > 1:
        matrix = _build_topic_channel_matrix(accounts, video_analytics)
        if matrix:
            sections.append(matrix)

    # --- Uploaded / Posted Content ---
    uploaded_section = _build_uploaded_content(db, accounts, video_analytics, max_per_channel=max_recent)
    if uploaded_section:
        sections.append(uploaded_section)

    # --- Pending Content ---
    if include_pending:
        pending = _build_pending_content(db)
        if pending:
            sections.append(pending)

    # --- Active Proposals ---
    if memory:
        proposals_section = _build_proposals(memory)
        if proposals_section:
            sections.append(proposals_section)

    # --- Memories ---
    if memory:
        mem_section = _build_memories(memory)
        if mem_section:
            sections.append(mem_section)

    return "\n\n".join(sections)


# ---------------------------------------------------------------------------
# Section builders
# ---------------------------------------------------------------------------

def _build_operation_snapshot(db) -> str:
    """Pipeline status overview."""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    all_content = db.get_all_content()
    total = len(all_content)

    status_counts: Dict[str, int] = defaultdict(int)
    for c in all_content:
        status_counts[c.get("status", "unknown")] += 1

    jobs = db.get_upload_jobs()
    queued = sum(1 for j in jobs if j["status"] == "queued")
    running = sum(1 for j in jobs if j["status"] == "running")
    needs_action = sum(1 for j in jobs if j["status"] in (
        "needs_login", "needs_captcha", "needs_2fa", "ui_changed"
    ))

    lines = [
        "=== OPERATION SNAPSHOT ===",
        f"Time: {now}",
        f"Pipeline: {total} total | "
        f"{status_counts.get('scanned', 0)} unclassified | "
        f"{status_counts.get('classified', 0)} classified | "
        f"{status_counts.get('scheduled', 0)} scheduled | "
        f"{status_counts.get('uploading', 0)} uploading | "
        f"{status_counts.get('uploaded', 0)} uploaded",
        f"Upload Queue: {queued} queued, {running} running, {needs_action} need action",
    ]

    if status_counts.get("failed", 0) > 0:
        lines.append(f"⚠ {status_counts['failed']} failed items")

    return "\n".join(lines)


def _build_channel_profile(
    db,
    account: Dict[str, Any],
    account_video_analytics: List[Dict[str, Any]],
    max_recent: int,
) -> str:
    """Per-channel profile with analytics, capacity, and recent uploads."""
    aid = account["id"]
    name = account.get("name", "Unknown")
    status = account.get("status", "disconnected")

    rules = db.get_schedule_rules(aid) or {}
    ch_analytics = db.get_channel_analytics(aid) or {}

    max_longs = rules.get("max_longs_per_day", 2)
    max_shorts = rules.get("max_shorts_per_day", 6)
    jitter = rules.get("jitter_minutes", 30)
    allowed_topics = rules.get("topics", [])
    pref_long_times = rules.get("preferred_long_times", [])
    pref_short_times = rules.get("preferred_short_times", [])

    # Today's usage
    longs_today = db.count_uploads_today(aid, "longform")
    shorts_today = db.count_uploads_today(aid, "short")

    lines = [
        f"=== CHANNEL: {name} [{aid}] ===",
        f"Status: {status} | Cap: {max_longs} long + {max_shorts} short/day",
        f"Today: {longs_today}/{max_longs} longs, {shorts_today}/{max_shorts} shorts | "
        f"Remaining: {max(0, max_longs - longs_today)} long, {max(0, max_shorts - shorts_today)} short",
    ]

    if pref_long_times:
        lines.append(f"Long times: {', '.join(pref_long_times)} | Short times: {', '.join(pref_short_times)} | Jitter: ±{jitter}min")

    if allowed_topics:
        lines.append(f"Allowed topics: {', '.join(allowed_topics)}")

    # Channel analytics (28-day)
    if ch_analytics:
        subs = _fmt(ch_analytics.get("subscribers", 0))
        views = _fmt(ch_analytics.get("views_28d", 0))
        wt = ch_analytics.get("watch_time_hours_28d", 0)
        new_subs = ch_analytics.get("subscribers_28d", 0)
        impressions = _fmt(ch_analytics.get("impressions_28d", 0))
        ctr = ch_analytics.get("ctr_28d", 0)
        avg_view = ch_analytics.get("avg_percentage_viewed_28d", 0)
        stayed = ch_analytics.get("stayed_to_watch_28d", 0)
        engaged = _fmt(ch_analytics.get("engaged_views_28d", 0))
        videos_added = ch_analytics.get("videos_added_28d", 0)

        lines.append(f"Subs: {subs} | 28d: {views} views | {wt:.1f}h watch | +{new_subs} subs")
        lines.append(f"Impressions: {impressions} | CTR: {ctr:.1f}% | Avg view: {avg_view:.0f}% | Stayed: {stayed:.0f}%")
        lines.append(f"Engaged: {engaged} | Videos added: {videos_added}")

        # Audience breakdown
        unique = _fmt(ch_analytics.get("unique_viewers_28d", 0))
        new_v = _fmt(ch_analytics.get("new_viewers_28d", 0))
        ret_v = _fmt(ch_analytics.get("returning_viewers_28d", 0))
        casual = _fmt(ch_analytics.get("casual_viewers_28d", 0))
        regular = _fmt(ch_analytics.get("regular_viewers_28d", 0))
        if ch_analytics.get("unique_viewers_28d", 0) > 0:
            lines.append(f"Audience: {unique} unique | {new_v} new | {ret_v} returning | {casual} casual | {regular} regular")

    # Topic performance (from video analytics for this account)
    if account_video_analytics:
        topic_perf = _compute_topic_performance(account_video_analytics)
        if topic_perf:
            parts = []
            for topic, stats in sorted(topic_perf.items(), key=lambda x: -x[1]["avg_views"]):
                avg_v = _fmt(stats["avg_views"])
                avg_ctr = stats["avg_ctr"]
                count = stats["count"]
                star = " ★" if stats == max(topic_perf.values(), key=lambda s: s["avg_views"]) else ""
                parts.append(f"{topic}: {count}vid {avg_v}views {avg_ctr:.1f}%CTR{star}")
            lines.append(f"Topic perf: {' | '.join(parts)}")

    # Recent uploads
    if account_video_analytics:
        # Filter out None values and sort
        valid_analytics = [x for x in account_video_analytics if x.get("uploaded_at")]
        recent = sorted(valid_analytics, key=lambda x: x.get("uploaded_at", ""), reverse=True)[:max_recent]
        if recent:
            recent_parts = []
            for v in recent:
                fname = _short_name(v.get("file_name", "?"))
                views = _fmt(v.get("views", 0))
                ctr = v.get("ctr", 0)
                uploaded = _relative_time(v.get("uploaded_at", ""))
                recent_parts.append(f'"{fname}" {uploaded} {views}views {ctr:.1f}%CTR')
            lines.append(f"Recent: {' | '.join(recent_parts)}")

    # Scheduled items for this account
    scheduled = db.get_all_content(status="scheduled")
    account_scheduled = [s for s in scheduled if s.get("account_id") == aid]
    if account_scheduled:
        account_scheduled.sort(key=lambda s: s.get("scheduled_at", ""))
        next_items = account_scheduled[:3]
        sched_parts = []
        for s in next_items:
            fname = _short_name(s.get("file_name", "?"))
            stime = s.get("scheduled_at", "?")[:16] if s.get("scheduled_at") else "?"
            sched_parts.append(f'"{fname}" [{s["id"]}] @ {stime}')
        lines.append(f"Pending: {len(account_scheduled)} scheduled (next: {', '.join(sched_parts)})")

    return "\n".join(lines)


def _build_topic_channel_matrix(
    accounts: List[Dict[str, Any]],
    video_analytics: Dict[str, List[Dict[str, Any]]],
) -> Optional[str]:
    """Build topic × channel performance matrix."""
    if not video_analytics:
        return None

    # Collect all topics across all accounts
    all_topics: set = set()
    account_topic_perf: Dict[str, Dict[str, Dict[str, float]]] = {}

    for account in accounts:
        aid = account["id"]
        vids = video_analytics.get(aid, [])
        if not vids:
            continue
        perf = _compute_topic_performance(vids)
        if perf:
            account_topic_perf[aid] = perf
            all_topics.update(perf.keys())

    if not all_topics or len(account_topic_perf) < 2:
        return None

    lines = ["=== TOPIC × CHANNEL MATRIX ==="]

    # Header
    acct_names = {a["id"]: a.get("name", a["id"])[:12] for a in accounts if a["id"] in account_topic_perf}
    header = f"{'Topic':<12}"
    for aid, name in acct_names.items():
        header += f" | {name} (views/CTR)"
    header += " | Best Fit"
    lines.append(header)

    for topic in sorted(all_topics):
        row = f"{topic:<12}"
        best_aid = None
        best_score = -1

        for aid, name in acct_names.items():
            perf = account_topic_perf.get(aid, {}).get(topic)
            if perf:
                avg_v = _fmt(perf["avg_views"])
                avg_ctr = perf["avg_ctr"]
                row += f" | {avg_v}/{avg_ctr:.1f}%"
                # Score = views × CTR for best fit
                score = perf["avg_views"] * perf["avg_ctr"]
                if score > best_score:
                    best_score = score
                    best_aid = aid
            else:
                row += f" | —"

        best_name = acct_names.get(best_aid, "—") if best_aid else "—"
        row += f" | {best_name}"
        lines.append(row)

    return "\n".join(lines)


def _build_uploaded_content(
    db,
    accounts: List[Dict[str, Any]],
    video_analytics: Dict[str, List[Dict[str, Any]]],
    max_per_channel: int = 10,
) -> Optional[str]:
    """List uploaded/posted content per channel with titles, dates, and analytics."""
    uploaded = db.get_all_content(status="uploaded")
    if not uploaded:
        return None

    # Build account name lookup
    acct_names = {a["id"]: a.get("name", a["id"]) for a in accounts}

    # Build analytics lookup: content_id → latest analytics dict
    analytics_by_content: Dict[str, Dict[str, Any]] = {}
    for _aid, vids in video_analytics.items():
        for v in vids:
            cid = v.get("content_id")
            if cid:
                analytics_by_content[cid] = v

    # Group by account
    by_account: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    unassigned: List[Dict[str, Any]] = []
    for item in uploaded:
        aid = item.get("account_id")
        if aid:
            by_account[aid].append(item)
        else:
            unassigned.append(item)

    lines = [f"=== UPLOADED / POSTED CONTENT ({len(uploaded)} total) ==="]
    has_any_analytics = bool(analytics_by_content)

    for aid, items in by_account.items():
        channel_name = acct_names.get(aid, aid)
        # Filter out None values before sorting
        valid_items = [x for x in items if x.get("uploaded_at")]
        valid_items.sort(key=lambda x: x.get("uploaded_at", ""), reverse=True)

        lines.append(f"\n-- {channel_name} ({len(valid_items)} posted) --")

        for item in valid_items[:max_per_channel]:
            cid = item["id"]
            fname = _short_name(item.get("file_name", "?"))

            # Parse title from metadata JSON
            title = ""
            if item.get("metadata"):
                try:
                    meta = json.loads(item["metadata"])
                    title = meta.get("title", "")
                except (json.JSONDecodeError, TypeError):
                    pass
            display_name = title if title else fname

            uploaded_at = _relative_time(item.get("uploaded_at", ""))
            yt_id = item.get("youtube_video_id", "")
            yt_tag = f" yt:{yt_id}" if yt_id and yt_id != "uploaded_no_url" else ""

            # Per-video analytics if available
            va = analytics_by_content.get(cid)
            if va:
                views = _fmt(va.get("views", 0))
                ctr = va.get("ctr", 0)
                avg_pct = va.get("avg_percentage_viewed", 0)
                likes = va.get("likes", 0)
                lines.append(
                    f'[{cid}] "{display_name}" {uploaded_at}{yt_tag}'
                    f" | {views} views {ctr:.1f}%CTR {avg_pct:.0f}%avgView {likes}likes"
                )
            else:
                lines.append(f'[{cid}] "{display_name}" {uploaded_at}{yt_tag}')

    if unassigned:
        lines.append(f"\n-- Unassigned ({len(unassigned)} posted) --")
        for item in unassigned[:5]:
            fname = _short_name(item.get("file_name", "?"))
            lines.append(f'[{item["id"]}] "{fname}" {_relative_time(item.get("uploaded_at", ""))}')

    if not has_any_analytics and len(uploaded) > 0:
        lines.append("\n⚠ No per-video analytics scraped yet. Suggest: run an analytics scrape to get views/CTR data.")

    return "\n".join(lines)


def _build_pending_content(db) -> Optional[str]:
    """List content awaiting decisions (classified but not scheduled)."""
    unscheduled = db.get_unscheduled_content()
    unclassified = db.get_unclassified_content()

    if not unscheduled and not unclassified:
        return None

    lines = ["=== PENDING CONTENT (needs decisions) ==="]

    for item in unclassified[:10]:
        fname = _short_name(item.get("file_name", "?"))
        ctype = item.get("type", "?")
        lines.append(f'[{item["id"]}] "{fname}" {ctype} — NEEDS CLASSIFICATION')

    for item in unscheduled[:15]:
        fname = _short_name(item.get("file_name", "?"))
        ctype = item.get("type", "?")
        cls_str = ""
        if item.get("classification"):
            try:
                cls = json.loads(item["classification"])
                topic = cls.get("topic", "?")
                energy = cls.get("energy", "?")
                virality = cls.get("virality", "?")
                time_sensitive = cls.get("time_sensitive", False)
                ts_tag = " TIME_SENSITIVE" if time_sensitive else ""
                cls_str = f" {topic} energy:{energy} virality:{virality}{ts_tag}"
            except (json.JSONDecodeError, TypeError):
                pass
        lines.append(f'[{item["id"]}] "{fname}" {ctype}{cls_str}')

    return "\n".join(lines)


def _build_proposals(memory) -> Optional[str]:
    """Include active proposals in context."""
    try:
        proposals = memory.get_pending_proposals()
    except Exception:
        return None

    if not proposals:
        return None

    lines = ["=== ACTIVE PROPOSALS ==="]
    for p in proposals:
        actions_desc = ", ".join(a.get("action", "?") for a in p.get("actions", []))
        auto_at = p.get("auto_execute_at", "?")[:16] if p.get("auto_execute_at") else "?"
        lines.append(f"[{p['id']}] {p['reasoning'][:80]} | Actions: {actions_desc} | Auto-exec: {auto_at}")

    return "\n".join(lines)


def _build_memories(memory) -> Optional[str]:
    """Include long-term memories for context."""
    try:
        memories = memory.get_memories(limit=30)
    except Exception:
        return None

    if not memories:
        return None

    lines = ["=== MEMORIES ==="]
    for m in memories:
        mtype = m.get("type", "fact")
        content = m.get("content", "")[:120]
        lines.append(f"[{mtype}] {content}")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _compute_topic_performance(
    video_analytics: List[Dict[str, Any]],
) -> Dict[str, Dict[str, Any]]:
    """Aggregate video analytics by topic.

    Returns: {topic: {count, avg_views, avg_ctr, total_views}}
    """
    topic_data: Dict[str, List[Dict]] = defaultdict(list)
    for v in video_analytics:
        topic = v.get("topic", "other").lower()
        topic_data[topic].append(v)

    result = {}
    for topic, vids in topic_data.items():
        views = [v.get("views", 0) for v in vids]
        ctrs = [v.get("ctr", 0) for v in vids]
        result[topic] = {
            "count": len(vids),
            "avg_views": sum(views) / len(views) if views else 0,
            "avg_ctr": sum(ctrs) / len(ctrs) if ctrs else 0,
            "total_views": sum(views),
        }
    return result


def _fmt(n) -> str:
    """Compact number display: 1200 → '1.2K', 1500000 → '1.5M'."""
    if not isinstance(n, (int, float)):
        try:
            n = float(n)
        except (TypeError, ValueError):
            return str(n)

    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}K"
    return str(int(n))


def _short_name(filename: str, max_len: int = 35) -> str:
    """Truncate filename for display."""
    if len(filename) <= max_len:
        return filename
    return filename[:max_len - 3] + "..."


def _relative_time(iso_str: str) -> str:
    """Convert ISO timestamp to relative time like '3d ago'."""
    if not iso_str:
        return "?"
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        now = datetime.now(timezone.utc)
        delta = now - dt
        days = delta.days
        if days == 0:
            hours = delta.seconds // 3600
            if hours == 0:
                return "just now"
            return f"{hours}h ago"
        if days < 30:
            return f"{days}d ago"
        return f"{days // 30}mo ago"
    except Exception:
        return "?"
