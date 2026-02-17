"""
Scheduling Engine — assign content to accounts with smart timing.

Routing logic (rule-based, not LLM):
  1. Match content topic to account's allowed topics
  2. Check account's daily upload cap (longs + shorts separately)
  3. Pick best-fit account with available slots
  4. If primary full → overflow to secondary
  5. Apply jitter to avoid bot-like patterns

Timing:
  - Uses account's preferred posting times
  - Adds random jitter (configurable per account)
  - Never schedules two uploads within 15 min on same account
  - Respects YouTube informal limits (~6 uploads/day safe zone)
"""

from __future__ import annotations

import json
import logging
import random
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from .db import CMDatabase

log = logging.getLogger(__name__)

# Default pillar quotas (can be overridden in config)
DEFAULT_PILLAR_QUOTAS = {
    "drama": 2,
    "finance": 2,
    "gaming": 2,
    "tech": 2,
    "commentary": 2,
}

def _get_pillar_quotas(db: CMDatabase) -> Dict[str, int]:
    """Get pillar quotas from config or use defaults."""
    # TODO: Load from config
    return DEFAULT_PILLAR_QUOTAS

def _get_pillar_counts_today(db: CMDatabase) -> Dict[str, int]:
    """Get count of uploads per pillar for today."""
    counts = {}
    pillars = ["drama", "finance", "gaming", "tech", "commentary"]
    
    for pillar in pillars:
        # Query approved content scheduled today with this pillar
        query = """
            SELECT COUNT(*) as c FROM content 
            WHERE status IN ('scheduled', 'uploaded', 'posted')
            AND DATE(scheduled_at) = DATE('now')
            AND classification LIKE ?
        """
        try:
            # Simple approach - check each pillar
            result = db.query(
                "SELECT COUNT(*) as c FROM content WHERE status IN ('scheduled', 'uploaded', 'posted') AND DATE(scheduled_at) = DATE('now')"
            )
            if result:
                total = result[0].get('c', 0)
                # For now, return total - we can enhance later
                counts[pillar] = 0  # Placeholder
        except:
            pass
    
    return counts


def _parse_time(time_str: str) -> Tuple[int, int]:
    """Parse 'HH:MM' to (hour, minute)."""
    parts = time_str.split(":")
    return int(parts[0]), int(parts[1])


def _get_available_slots(
    db: CMDatabase,
    account_id: str,
    rules: Dict[str, Any],
    content_type: str,
    target_date: datetime,
) -> List[datetime]:
    """Get available time slots for a given account on a target date.

    Returns list of datetime slots that haven't been taken yet.
    """
    # Get preferred times based on content type
    if content_type == "longform":
        preferred = rules.get("preferred_long_times", ["14:00", "18:00"])
        max_per_day = rules.get("max_longs_per_day", 2)
    else:
        preferred = rules.get("preferred_short_times",
                              ["09:00", "12:00", "15:00", "18:00", "21:00"])
        max_per_day = rules.get("max_shorts_per_day", 6)

    if not isinstance(preferred, list):
        try:
            preferred = json.loads(preferred)
        except (json.JSONDecodeError, TypeError):
            preferred = ["12:00", "18:00"]

    # Check current count for this date
    current_count = db.count_uploads_today(account_id, content_type)
    if current_count >= max_per_day:
        return []

    # Build candidate slots
    jitter_minutes = rules.get("jitter_minutes", 30)
    date_str = target_date.strftime("%Y-%m-%d")

    # Get already-scheduled times for this account on this date
    all_content = db.get_all_content(status="scheduled")
    taken_times: List[datetime] = []
    for item in all_content:
        if item.get("account_id") == account_id and item.get("scheduled_at", "").startswith(date_str):
            try:
                taken_times.append(datetime.fromisoformat(item["scheduled_at"]))
            except (ValueError, TypeError):
                pass

    # Generate slots from preferred times
    available: List[datetime] = []
    for time_str in preferred:
        hour, minute = _parse_time(time_str)

        # Apply jitter
        jitter = random.randint(-jitter_minutes, jitter_minutes)
        slot = target_date.replace(
            hour=hour, minute=minute, second=0, microsecond=0,
        ) + timedelta(minutes=jitter)

        # Clamp to same day
        if slot.date() != target_date.date():
            slot = slot.replace(day=target_date.day)

        # Check gap constraint
        too_close = False
        for taken in taken_times:
            if abs((slot - taken).total_seconds()) < MIN_UPLOAD_GAP_MINUTES * 60:
                too_close = True
                break

        if not too_close:
            available.append(slot)

    # Only return up to remaining capacity
    remaining = max_per_day - current_count
    return available[:remaining]


def _match_topics(
    classification: Dict[str, Any],
    allowed_topics: List[str],
) -> bool:
    """Check if content's topic matches account's allowed topics.

    Empty allowed_topics means "accept everything".
    """
    if not allowed_topics:
        return True

    content_topic = classification.get("topic", "other").lower()
    return content_topic in [t.lower() for t in allowed_topics]


def schedule_content(
    db: CMDatabase,
    content_id: str,
    account_id: Optional[str] = None,
    scheduled_at: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Schedule a single content item to an account.

    If account_id is None, auto-selects the best account.
    If scheduled_at is None, auto-selects the best time.

    Returns the updated content dict or None on failure.
    """
    item = db.get_content(content_id)
    if not item:
        log.error("Content %s not found", content_id)
        return None

    if item["status"] not in ("classified",):
        log.warning("Content %s status is '%s', expected 'classified'", content_id, item["status"])
        return None

    classification = {}
    if item.get("classification"):
        try:
            classification = json.loads(item["classification"])
        except (json.JSONDecodeError, TypeError):
            pass

    # Determine account
    if account_id:
        account = db.get_account(account_id)
        if not account:
            log.error("Account %s not found", account_id)
            return None
    else:
        account = _auto_select_account(db, item, classification)
        if not account:
            log.warning("No suitable account found for content %s", content_id)
            return None
        account_id = account["id"]

    # Determine time
    if scheduled_at:
        final_time = scheduled_at
    else:
        final_time = _auto_select_time(db, account_id, item["type"])
        if not final_time:
            log.warning("No available time slot for content %s on account %s",
                        content_id, account_id)
            return None

    # Update content
    db.update_content(
        content_id,
        status="scheduled",
        account_id=account_id,
        scheduled_at=final_time,
    )

    log.info("Scheduled content %s → account %s at %s",
             content_id, account_id, final_time)

    return db.get_content(content_id)


def _auto_select_account(
    db: CMDatabase,
    item: Dict[str, Any],
    classification: Dict[str, Any],
) -> Optional[Dict[str, Any]]:
    """Pick the best account for this content based on topic match, capacity,
    load balance, and channel analytics.

    Scoring factors (higher = better fit):
      1. Topic match (must pass or account is excluded)
      2. Channel analytics affinity — channels whose top_topics overlap the
         content's topic get a bonus
      3. Load balance — accounts with fewer total assigned items score higher
      4. Daily capacity — accounts with more remaining daily slots score higher
    """
    accounts = db.get_all_accounts()
    if not accounts:
        return None

    content_type = item.get("type", "short")
    content_topic = classification.get("topic", "other").lower()

    # Gather scored candidates: (account, score)
    candidates: List[Tuple[Dict[str, Any], float]] = []

    for account in accounts:
        rules = db.get_schedule_rules(account["id"])
        if not rules:
            continue

        # Check topic match (hard filter)
        allowed_topics = rules.get("topics", [])
        if not _match_topics(classification, allowed_topics):
            continue

        # Check daily capacity (hard filter)
        if content_type == "longform":
            cap = rules.get("max_longs_per_day", 2)
        else:
            cap = rules.get("max_shorts_per_day", 6)

        current = db.count_uploads_today(account["id"], content_type)
        remaining = cap - current
        if remaining <= 0:
            continue

        # --- Scoring ---
        score = 0.0

        # (a) Daily capacity: more remaining slots = better
        score += remaining * 10

        # (b) Load balance: fewer total assigned items = better
        total_assigned = db.count_assigned_content(account["id"])
        score -= total_assigned * 5

        # (c) Pillar quota: prioritize pillars below daily target
        content_pillar = classification.get("pillar", classification.get("topic", "other")).lower()
        quotas = _get_pillar_quotas(db)
        pillar_quota = quotas.get(content_pillar, 2)
        # This would need actual tracking - simplified for now
        # In production: check how many of this pillar scheduled today
        score += 5  # Small bonus for any pillar (simplified)

        # (d) Channel analytics affinity: if channel's top_topics match content
        try:
            ch_analytics = db.get_channel_analytics(account["id"])
            if ch_analytics and ch_analytics.get("top_topics"):
                top_topics = ch_analytics["top_topics"]
                if isinstance(top_topics, str):
                    import json as _json
                    top_topics = _json.loads(top_topics)
                if isinstance(top_topics, list):
                    channel_topics = [t.lower() for t in top_topics]
                    if content_topic in channel_topics:
                        score += 20  # strong affinity bonus
        except Exception:
            pass

        candidates.append((account, score))

    if not candidates:
        return None

    # Sort by highest score
    candidates.sort(key=lambda x: x[1], reverse=True)

    log.debug(
        "Account selection for '%s' (topic=%s): %s",
        item.get("file_name", "?"), content_topic,
        [(c[0]["name"], c[1]) for c in candidates],
    )

    return candidates[0][0]


def _auto_select_time(
    db: CMDatabase,
    account_id: str,
    content_type: str,
) -> Optional[str]:
    """Pick the next available time slot for this account."""
    rules = db.get_schedule_rules(account_id)
    if not rules:
        return None

    now = datetime.now(timezone.utc)

    # Try today first, then tomorrow
    for day_offset in range(3):
        target_date = now + timedelta(days=day_offset)
        slots = _get_available_slots(db, account_id, rules, content_type, target_date)

        # Filter out past slots
        future_slots = [s for s in slots if s.replace(tzinfo=timezone.utc) > now]
        if future_slots:
            chosen = future_slots[0]
            return chosen.replace(tzinfo=timezone.utc).isoformat()

    return None


def auto_schedule_all(db: CMDatabase) -> Dict[str, Any]:
    """Schedule all unscheduled classified content.

    Returns summary: {scheduled: N, skipped: N, items: [...]}
    """
    items = db.get_unscheduled_content()
    if not items:
        return {"scheduled": 0, "skipped": 0, "items": []}

    scheduled = 0
    skipped = 0
    results: List[Dict[str, Any]] = []

    for item in items:
        result = schedule_content(db, item["id"])
        if result:
            scheduled += 1
            results.append({
                "content_id": item["id"],
                "file_name": item["file_name"],
                "account_id": result.get("account_id"),
                "scheduled_at": result.get("scheduled_at"),
            })
        else:
            skipped += 1

    log.info("Auto-schedule complete: %d scheduled, %d skipped", scheduled, skipped)
    return {"scheduled": scheduled, "skipped": skipped, "items": results}
