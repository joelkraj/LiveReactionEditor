"""
Strategist Memory — persistent memory and strategy storage.

Two DB tables:
  cm_chat_history  — full conversation log (user + assistant messages)
  cm_memory        — extracted facts, preferences, strategies, and learnings

The strategist uses these to maintain continuity across sessions and
build an evolving understanding of what works for this creator.

Memory types:
  - preference   — User stated preferences ("I prefer clickbait titles")
  - strategy     — Learned strategies ("Sports content gets 2x views on Mondays")
  - fact         — Factual info ("Main channel focuses on gaming reactions")
  - insight      — Derived from analytics ("Shorts under 30s have 40% higher CTR")
  - goal         — User goals ("Hit 10k subs by March")
"""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

log = logging.getLogger(__name__)

_MEMORY_SCHEMA = """
CREATE TABLE IF NOT EXISTS cm_chat_history (
    id TEXT PRIMARY KEY,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    context_snapshot TEXT,
    source TEXT DEFAULT 'panel',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS cm_memory (
    id TEXT PRIMARY KEY,
    type TEXT NOT NULL,
    content TEXT NOT NULL,
    source TEXT,
    confidence REAL DEFAULT 1.0,
    last_referenced TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS cm_notifications (
    id TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    title TEXT NOT NULL,
    message TEXT NOT NULL,
    priority TEXT DEFAULT 'medium',
    read INTEGER DEFAULT 0,
    action_type TEXT,
    action_data TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS cm_proposals (
    id TEXT PRIMARY KEY,
    reasoning TEXT NOT NULL,
    actions TEXT NOT NULL,
    status TEXT DEFAULT 'pending',
    auto_execute_at TEXT,
    resolved_at TEXT,
    resolved_by TEXT,
    created_at TEXT NOT NULL
);

-- Strategic Performance Memory
CREATE TABLE IF NOT EXISTS cm_pillar_performance (
    pillar TEXT PRIMARY KEY,
    avg_watch_time REAL,
    avg_ctr REAL,
    avg_views REAL,
    total_videos INTEGER,
    best_title_pattern TEXT,
    best_thumbnail_pattern TEXT,
    best_post_time TEXT,
    top_emotions TEXT,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS cm_creator_performance (
    account_id TEXT PRIMARY KEY,
    avg_watch_time REAL,
    avg_ctr REAL,
    avg_views REAL,
    total_videos INTEGER,
    preferred_topics TEXT,
    style_notes TEXT,
    updated_at TEXT NOT NULL
);

-- A/B Testing
CREATE TABLE IF NOT EXISTS cm_ab_tests (
    test_id TEXT PRIMARY KEY,
    test_type TEXT NOT NULL,
    content_id TEXT,
    variants TEXT NOT NULL,
    winner TEXT,
    improvement_pct REAL,
    status TEXT DEFAULT 'running',
    created_at TEXT NOT NULL,
    concluded_at TEXT
);

-- Trend Predictions
CREATE TABLE IF NOT EXISTS cm_trend_predictions (
    topic TEXT PRIMARY KEY,
    predicted_peak TEXT,
    confidence REAL,
    status TEXT DEFAULT 'active',
    actual_peak TEXT,
    accuracy_score REAL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- Temporal Patterns (best posting times)
CREATE TABLE IF NOT EXISTS cm_temporal_patterns (
    id TEXT PRIMARY KEY,
    pillar TEXT,
    day_of_week TEXT,
    hour_of_day INTEGER,
    avg_ctr REAL,
    avg_watch_time REAL,
    sample_size INTEGER,
    updated_at TEXT NOT NULL
);
"""


class StrategyMemory:
    """Persistent memory system for the Content Strategist."""

    def __init__(self, db):
        """Initialize with a CMDatabase instance."""
        self.db = db
        self._ensure_tables()

    def _ensure_tables(self):
        """Create memory tables if they don't exist."""
        with self.db._connect() as conn:
            conn.executescript(_MEMORY_SCHEMA)
            # Migration: add source column to cm_chat_history if missing
            cursor = conn.execute("PRAGMA table_info(cm_chat_history)")
            columns = [row[1] for row in cursor.fetchall()]
            if "source" not in columns:
                conn.execute("ALTER TABLE cm_chat_history ADD COLUMN source TEXT DEFAULT 'panel'")

    # -------------------------------------------------------------------
    # Chat history
    # -------------------------------------------------------------------

    def add_message(self, role: str, content: str,
                    context_snapshot: Optional[str] = None,
                    source: str = "panel") -> str:
        """Add a message to chat history. Returns message ID."""
        msg_id = str(uuid.uuid4())[:8]
        now = datetime.now(timezone.utc).isoformat()
        with self.db._connect() as conn:
            conn.execute(
                "INSERT INTO cm_chat_history (id, role, content, context_snapshot, source, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (msg_id, role, content, context_snapshot, source, now),
            )
        return msg_id

    def get_recent_messages(self, limit: int = 20) -> List[Dict[str, Any]]:
        """Get the most recent chat messages."""
        with self.db._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM cm_chat_history ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in reversed(rows)]

    def get_messages_since(self, since_iso: str) -> List[Dict[str, Any]]:
        """Get messages since a given ISO timestamp."""
        with self.db._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM cm_chat_history WHERE created_at >= ? ORDER BY created_at",
                (since_iso,),
            ).fetchall()
        return [dict(r) for r in rows]

    # -------------------------------------------------------------------
    # Long-term memory
    # -------------------------------------------------------------------

    def add_memory(self, memory_type: str, content: str,
                   source: str = "chat", confidence: float = 1.0) -> str:
        """Store a new memory. Returns memory ID."""
        mem_id = str(uuid.uuid4())[:8]
        now = datetime.now(timezone.utc).isoformat()
        with self.db._connect() as conn:
            conn.execute(
                "INSERT INTO cm_memory (id, type, content, source, confidence, "
                "last_referenced, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (mem_id, memory_type, content, source, confidence, now, now, now),
            )
        log.info("Stored memory [%s]: %s — %s", memory_type, content[:60], mem_id)
        return mem_id

    def get_all_memories(self, memory_type: Optional[str] = None) -> List[Dict[str, Any]]:
        """Get all memories, optionally filtered by type."""
        with self.db._connect() as conn:
            if memory_type:
                rows = conn.execute(
                    "SELECT * FROM cm_memory WHERE type = ? ORDER BY updated_at DESC",
                    (memory_type,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM cm_memory ORDER BY updated_at DESC",
                ).fetchall()
        return [dict(r) for r in rows]

    def update_memory(self, memory_id: str, content: str,
                      confidence: Optional[float] = None):
        """Update a memory's content."""
        now = datetime.now(timezone.utc).isoformat()
        with self.db._connect() as conn:
            if confidence is not None:
                conn.execute(
                    "UPDATE cm_memory SET content = ?, confidence = ?, updated_at = ? WHERE id = ?",
                    (content, confidence, now, memory_id),
                )
            else:
                conn.execute(
                    "UPDATE cm_memory SET content = ?, updated_at = ? WHERE id = ?",
                    (content, now, memory_id),
                )

    def delete_memory(self, memory_id: str):
        """Delete a memory."""
        with self.db._connect() as conn:
            conn.execute("DELETE FROM cm_memory WHERE id = ?", (memory_id,))

    def search_memories(self, query: str, limit: int = 10) -> List[Dict[str, Any]]:
        """Simple keyword search across memories."""
        with self.db._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM cm_memory WHERE content LIKE ? ORDER BY updated_at DESC LIMIT ?",
                (f"%{query}%", limit),
            ).fetchall()
        return [dict(r) for r in rows]

    # -------------------------------------------------------------------
    # Notifications
    # -------------------------------------------------------------------

    def add_notification(self, source: str, title: str, message: str,
                         priority: str = "medium",
                         action_type: str = "", action_data: str = "") -> str:
        """Create an in-app notification. Returns notification ID."""
        notif_id = str(uuid.uuid4())[:8]
        now = datetime.now(timezone.utc).isoformat()
        with self.db._connect() as conn:
            conn.execute(
                "INSERT INTO cm_notifications (id, source, title, message, priority, "
                "action_type, action_data, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (notif_id, source, title, message, priority, action_type, action_data, now),
            )
        return notif_id

    def get_unread_notifications(self) -> List[Dict[str, Any]]:
        """Get all unread notifications."""
        with self.db._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM cm_notifications WHERE read = 0 ORDER BY created_at DESC",
            ).fetchall()
        return [dict(r) for r in rows]

    def get_recent_notifications(self, limit: int = 20) -> List[Dict[str, Any]]:
        """Get recent notifications."""
        with self.db._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM cm_notifications ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def mark_notification_read(self, notif_id: str):
        """Mark a notification as read."""
        with self.db._connect() as conn:
            conn.execute(
                "UPDATE cm_notifications SET read = 1 WHERE id = ?", (notif_id,),
            )

    def mark_all_read(self):
        """Mark all notifications as read."""
        with self.db._connect() as conn:
            conn.execute("UPDATE cm_notifications SET read = 1")

    def get_memories(self, limit: int = 30) -> List[Dict[str, Any]]:
        """Get memories for context injection (alias for get_all_memories with limit)."""
        with self.db._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM cm_memory ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    # -------------------------------------------------------------------
    # Proposals
    # -------------------------------------------------------------------

    def create_proposal(
        self, reasoning: str, actions: List[Dict],
        auto_execute_minutes: int = 30,
    ) -> str:
        """Create a proactive action proposal. Returns proposal ID."""
        proposal_id = str(uuid.uuid4())[:8]
        now = datetime.now(timezone.utc)
        auto_at = (now + timedelta(minutes=auto_execute_minutes)).isoformat()
        with self.db._connect() as conn:
            conn.execute(
                "INSERT INTO cm_proposals (id, reasoning, actions, status, auto_execute_at, created_at) "
                "VALUES (?, ?, ?, 'pending', ?, ?)",
                (proposal_id, reasoning, json.dumps(actions), auto_at, now.isoformat()),
            )
        log.info("Created proposal %s (auto-execute in %dm)", proposal_id, auto_execute_minutes)
        return proposal_id

    def get_pending_proposals(self) -> List[Dict[str, Any]]:
        """Get all pending proposals."""
        with self.db._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM cm_proposals WHERE status = 'pending' ORDER BY created_at DESC",
            ).fetchall()
        results = []
        for r in rows:
            d = dict(r)
            try:
                d["actions"] = json.loads(d["actions"])
            except (json.JSONDecodeError, TypeError):
                d["actions"] = []
            results.append(d)
        return results

    def get_proposal(self, proposal_id: str) -> Optional[Dict[str, Any]]:
        """Get a single proposal by ID."""
        with self.db._connect() as conn:
            row = conn.execute(
                "SELECT * FROM cm_proposals WHERE id = ?", (proposal_id,),
            ).fetchone()
        if not row:
            return None
        d = dict(row)
        try:
            d["actions"] = json.loads(d["actions"])
        except (json.JSONDecodeError, TypeError):
            d["actions"] = []
        return d

    def resolve_proposal(self, proposal_id: str, status: str, resolved_by: str = "user"):
        """Resolve a proposal: approved, rejected, executed, expired."""
        now = datetime.now(timezone.utc).isoformat()
        with self.db._connect() as conn:
            conn.execute(
                "UPDATE cm_proposals SET status = ?, resolved_at = ?, resolved_by = ? WHERE id = ?",
                (status, now, resolved_by, proposal_id),
            )

    def get_auto_execute_due(self) -> List[Dict[str, Any]]:
        """Get pending proposals whose auto-execute time has passed."""
        now = datetime.now(timezone.utc).isoformat()
        with self.db._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM cm_proposals WHERE status = 'pending' AND auto_execute_at <= ?",
                (now,),
            ).fetchall()
        results = []
        for r in rows:
            d = dict(r)
            try:
                d["actions"] = json.loads(d["actions"])
            except (json.JSONDecodeError, TypeError):
                d["actions"] = []
            results.append(d)
        return results

    # -------------------------------------------------------------------
    # Strategic Performance Memory (Pillar & Creator)
    # -------------------------------------------------------------------

    def update_pillar_performance(
        self,
        pillar: str,
        avg_watch_time: float = None,
        avg_ctr: float = None,
        avg_views: float = None,
        total_videos: int = None,
        best_title_pattern: str = None,
        best_thumbnail_pattern: str = None,
        best_post_time: str = None,
        top_emotions: str = None,
    ):
        """Update performance metrics for a content pillar."""
        now = datetime.now(timezone.utc).isoformat()
        
        # Get existing to preserve data
        existing = self.get_pillar_performance(pillar)
        
        with self.db._connect() as conn:
            conn.execute(
                """INSERT OR REPLACE INTO cm_pillar_performance 
                (pillar, avg_watch_time, avg_ctr, avg_views, total_videos, 
                 best_title_pattern, best_thumbnail_pattern, best_post_time, 
                 top_emotions, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    pillar,
                    avg_watch_time or existing.get("avg_watch_time"),
                    avg_ctr or existing.get("avg_ctr"),
                    avg_views or existing.get("avg_views"),
                    total_videos or existing.get("total_videos", 0),
                    best_title_pattern or existing.get("best_title_pattern"),
                    best_thumbnail_pattern or existing.get("best_thumbnail_pattern"),
                    best_post_time or existing.get("best_post_time"),
                    top_emotions or existing.get("top_emotions"),
                    now,
                ),
            )
        log.info("Updated pillar performance: %s", pillar)

    def get_pillar_performance(self, pillar: str) -> Dict[str, Any]:
        """Get performance metrics for a pillar."""
        with self.db._connect() as conn:
            row = conn.execute(
                "SELECT * FROM cm_pillar_performance WHERE pillar = ?", (pillar,),
            ).fetchone()
        return dict(row) if row else {}

    def get_all_pillar_performance(self) -> List[Dict[str, Any]]:
        """Get all pillar performance data."""
        with self.db._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM cm_pillar_performance ORDER BY avg_views DESC",
            ).fetchall()
        return [dict(r) for r in rows]

    def update_creator_performance(
        self,
        account_id: str,
        avg_watch_time: float = None,
        avg_ctr: float = None,
        avg_views: float = None,
        total_videos: int = None,
        preferred_topics: str = None,
        style_notes: str = None,
    ):
        """Update performance metrics for a creator/account."""
        now = datetime.now(timezone.utc).isoformat()
        
        existing = self.get_creator_performance(account_id)
        
        with self.db._connect() as conn:
            conn.execute(
                """INSERT OR REPLACE INTO cm_creator_performance 
                (account_id, avg_watch_time, avg_ctr, avg_views, total_videos,
                 preferred_topics, style_notes, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    account_id,
                    avg_watch_time or existing.get("avg_watch_time"),
                    avg_ctr or existing.get("avg_ctr"),
                    avg_views or existing.get("avg_views"),
                    total_videos or existing.get("total_videos", 0),
                    preferred_topics or existing.get("preferred_topics"),
                    style_notes or existing.get("style_notes"),
                    now,
                ),
            )

    def get_creator_performance(self, account_id: str) -> Dict[str, Any]:
        """Get performance metrics for a creator."""
        with self.db._connect() as conn:
            row = conn.execute(
                "SELECT * FROM cm_creator_performance WHERE account_id = ?", (account_id,),
            ).fetchone()
        return dict(row) if row else {}

    # -------------------------------------------------------------------
    # A/B Testing
    # -------------------------------------------------------------------

    def create_ab_test(
        self,
        test_type: str,
        content_id: str,
        variants: List[Dict],
    ) -> str:
        """Create a new A/B test. Returns test_id."""
        test_id = str(uuid.uuid4())[:8]
        now = datetime.now(timezone.utc).isoformat()
        
        with self.db._connect() as conn:
            conn.execute(
                """INSERT INTO cm_ab_tests 
                (test_id, test_type, content_id, variants, status, created_at)
                VALUES (?, ?, ?, ?, 'running', ?)""",
                (test_id, test_type, content_id, json.dumps(variants), now),
            )
        log.info("Created A/B test: %s (%s)", test_id, test_type)
        return test_id

    def conclude_ab_test(
        self,
        test_id: str,
        winner: str,
        improvement_pct: float = None,
    ):
        """Conclude an A/B test with winner."""
        now = datetime.now(timezone.utc).isoformat()
        
        with self.db._connect() as conn:
            conn.execute(
                """UPDATE cm_ab_tests 
                SET winner = ?, improvement_pct = ?, status = 'concluded', concluded_at = ?
                WHERE test_id = ?""",
                (winner, improvement_pct, now, test_id),
            )
        log.info("Concluded A/B test %s: winner=%s", test_id, winner)

    def get_ab_test(self, test_id: str) -> Dict[str, Any]:
        """Get A/B test details."""
        with self.db._connect() as conn:
            row = conn.execute(
                "SELECT * FROM cm_ab_tests WHERE test_id = ?", (test_id,),
            ).fetchone()
        if not row:
            return {}
        d = dict(row)
        d["variants"] = json.loads(d.get("variants", "[]"))
        return d

    def get_recent_ab_tests(self, limit: int = 10) -> List[Dict[str, Any]]:
        """Get recent A/B tests."""
        with self.db._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM cm_ab_tests ORDER BY created_at DESC LIMIT ?", (limit,),
            ).fetchall()
        results = []
        for r in rows:
            d = dict(r)
            d["variants"] = json.loads(d.get("variants", "[]"))
            results.append(d)
        return results

    # -------------------------------------------------------------------
    # Trend Predictions
    # -------------------------------------------------------------------

    def add_trend_prediction(
        self,
        topic: str,
        predicted_peak: str,
        confidence: float,
    ) -> str:
        """Add a trend prediction."""
        now = datetime.now(timezone.utc).isoformat()
        
        with self.db._connect() as conn:
            conn.execute(
                """INSERT OR REPLACE INTO cm_trend_predictions
                (topic, predicted_peak, confidence, status, created_at, updated_at)
                VALUES (?, ?, ?, 'active', ?, ?)""",
                (topic, predicted_peak, confidence, now, now),
            )
        log.info("Added trend prediction: %s (peak: %s)", topic, predicted_peak)
        return topic

    def get_trend_prediction(self, topic: str) -> Dict[str, Any]:
        """Get trend prediction for a topic."""
        with self.db._connect() as conn:
            row = conn.execute(
                "SELECT * FROM cm_trend_predictions WHERE topic = ? AND status = 'active'",
                (topic,),
            ).fetchone()
        return dict(row) if row else {}

    def get_active_trends(self, limit: int = 20) -> List[Dict[str, Any]]:
        """Get all active trend predictions."""
        with self.db._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM cm_trend_predictions WHERE status = 'active' ORDER BY confidence DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def update_trend_accuracy(
        self,
        topic: str,
        actual_peak: str,
        accuracy_score: float,
    ):
        """Update trend prediction with actual outcome."""
        now = datetime.now(timezone.utc).isoformat()
        
        with self.db._connect() as conn:
            conn.execute(
                """UPDATE cm_trend_predictions
                SET actual_peak = ?, accuracy_score = ?, status = 'concluded', updated_at = ?
                WHERE topic = ?""",
                (actual_peak, accuracy_score, now, topic),
            )

    # -------------------------------------------------------------------
    # Temporal Patterns
    # -------------------------------------------------------------------

    def add_temporal_pattern(
        self,
        pillar: str,
        day_of_week: str,
        hour_of_day: int,
        avg_ctr: float,
        avg_watch_time: float,
        sample_size: int = 1,
    ):
        """Add a temporal posting pattern."""
        now = datetime.now(timezone.utc).isoformat()
        
        with self.db._connect() as conn:
            conn.execute(
                """INSERT OR REPLACE INTO cm_temporal_patterns
                (id, pillar, day_of_week, hour_of_day, avg_ctr, avg_watch_time, sample_size, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (f"{pillar}_{day_of_week}_{hour_of_day}", pillar, day_of_week, hour_of_day,
                 avg_ctr, avg_watch_time, sample_size, now),
            )

    def get_optimal_post_time(
        self,
        pillar: str = None,
    ) -> Dict[str, Any]:
        """Get optimal posting time for a pillar."""
        with self.db._connect() as conn:
            if pillar:
                row = conn.execute(
                    """SELECT day_of_week, hour_of_day, avg_ctr, avg_watch_time
                    FROM cm_temporal_patterns
                    WHERE pillar = ? AND sample_size >= 5
                    ORDER BY avg_ctr DESC LIMIT 1""",
                    (pillar,),
                ).fetchone()
            else:
                row = conn.execute(
                    """SELECT day_of_week, hour_of_day, avg_ctr, avg_watch_time
                    FROM cm_temporal_patterns
                    WHERE sample_size >= 10
                    ORDER BY avg_ctr DESC LIMIT 1""",
                ).fetchone()
        
        if row:
            return {
                "day_of_week": row[0],
                "hour_of_day": row[1],
                "avg_ctr": row[2],
                "avg_watch_time": row[3],
            }
        # Default fallback
        return {"day_of_week": "Saturday", "hour_of_day": 14, "avg_ctr": 0.05, "avg_watch_time": 0.5}

    # -------------------------------------------------------------------
    # Utility: Auto-update from Analytics
    # -------------------------------------------------------------------

    def learn_from_upload(
        self,
        pillar: str,
        account_id: str,
        views: int,
        ctr: float,
        watch_time: float,
        title: str = None,
        thumbnail: str = None,
        post_time: str = None,
    ):
        """Learn from an uploaded video's performance."""
        
        # Update pillar performance
        existing_pillar = self.get_pillar_performance(pillar)
        old_views = existing_pillar.get("avg_views", 0)
        old_count = existing_pillar.get("total_videos", 0)
        
        new_count = old_count + 1
        new_avg_views = ((old_views * old_count) + views) / new_count
        new_avg_ctr = ((existing_pillar.get("avg_ctr", ctr) * old_count) + ctr) / new_count
        new_avg_watch = ((existing_pillar.get("avg_watch_time", watch_time) * old_count) + watch_time) / new_count
        
        self.update_pillar_performance(
            pillar=pillar,
            avg_views=new_avg_views,
            avg_ctr=new_avg_ctr,
            avg_watch_time=new_avg_watch,
            total_videos=new_count,
            best_title_pattern=title,
            best_thumbnail_pattern=thumbnail,
            best_post_time=post_time,
        )
        
        # Update creator performance
        existing_creator = self.get_creator_performance(account_id)
        old_c_views = existing_creator.get("avg_views", 0)
        old_c_count = existing_creator.get("total_videos", 0)
        
        new_c_count = old_c_count + 1
        new_c_avg_views = ((old_c_views * old_c_count) + views) / new_c_count
        new_c_avg_ctr = ((existing_creator.get("avg_ctr", ctr) * old_c_count) + ctr) / new_c_count
        new_c_avg_watch = ((existing_creator.get("avg_watch_time", watch_time) * old_c_count) + watch_time) / new_c_count
        
        self.update_creator_performance(
            account_id=account_id,
            avg_views=new_c_avg_views,
            avg_ctr=new_c_avg_ctr,
            avg_watch_time=new_c_avg_watch,
            total_videos=new_c_count,
        )
        
        # Update temporal pattern if post_time provided
        if post_time:
            try:
                from datetime import datetime
                post_dt = datetime.fromisoformat(post_time.replace("Z", "+00:00"))
                day_of_week = post_dt.strftime("%A")
                hour = post_dt.hour
                
                self.add_temporal_pattern(
                    pillar=pillar,
                    day_of_week=day_of_week,
                    hour_of_day=hour,
                    avg_ctr=ctr,
                    avg_watch_time=watch_time,
                    sample_size=1,
                )
            except Exception as e:
                log.warning("Failed to update temporal pattern: %s", e)
        
        log.info("Learned from upload: %s (%s) - %d views, %.1f%% CTR", 
                 pillar, account_id, views, ctr * 100)
