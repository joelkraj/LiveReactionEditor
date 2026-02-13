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
