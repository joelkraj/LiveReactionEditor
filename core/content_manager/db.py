"""
SQLite database for Content Manager.

Stores content inventory, accounts, upload jobs, analytics, and scheduling rules.
Database lives at {workspace}/lre.db (shared with Shorts Factory).
"""

import sqlite3
import uuid
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Dict, Optional, Any

log = logging.getLogger(__name__)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS cm_accounts (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    platform TEXT DEFAULT 'youtube',
    profile_path TEXT,
    channel_url TEXT,
    status TEXT DEFAULT 'disconnected',
    daily_upload_cap INTEGER DEFAULT 4,
    description_append TEXT,
    last_login_at TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS cm_content (
    id TEXT PRIMARY KEY,
    file_path TEXT NOT NULL UNIQUE,
    file_name TEXT,
    type TEXT NOT NULL,
    source TEXT,
    duration_seconds REAL,
    file_size_bytes INTEGER,
    status TEXT DEFAULT 'scanned',
    transcript TEXT,
    classification TEXT,
    metadata TEXT,
    account_id TEXT,
    scheduled_at TEXT,
    uploaded_at TEXT,
    youtube_video_id TEXT,
    error_message TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (account_id) REFERENCES cm_accounts(id)
);

CREATE TABLE IF NOT EXISTS cm_upload_jobs (
    id TEXT PRIMARY KEY,
    content_id TEXT NOT NULL,
    account_id TEXT NOT NULL,
    status TEXT DEFAULT 'queued',
    current_step TEXT,
    last_success_step TEXT,
    retry_count INTEGER DEFAULT 0,
    max_retries INTEGER DEFAULT 3,
    artifact_path TEXT,
    error_message TEXT,
    started_at TEXT,
    completed_at TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (content_id) REFERENCES cm_content(id),
    FOREIGN KEY (account_id) REFERENCES cm_accounts(id)
);

CREATE TABLE IF NOT EXISTS cm_analytics (
    id TEXT PRIMARY KEY,
    content_id TEXT,
    youtube_video_id TEXT,
    views INTEGER DEFAULT 0,
    watch_time_hours REAL DEFAULT 0,
    avg_view_duration_seconds REAL DEFAULT 0,
    avg_percentage_viewed REAL DEFAULT 0,
    ctr REAL DEFAULT 0,
    likes INTEGER DEFAULT 0,
    comments INTEGER DEFAULT 0,
    subscribers_gained INTEGER DEFAULT 0,
    scraped_at TEXT,
    FOREIGN KEY (content_id) REFERENCES cm_content(id)
);

CREATE TABLE IF NOT EXISTS cm_channel_analytics (
    id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL,
    subscribers INTEGER DEFAULT 0,
    total_views INTEGER DEFAULT 0,
    views_28d INTEGER DEFAULT 0,
    watch_time_hours_28d REAL DEFAULT 0,
    subscribers_28d INTEGER DEFAULT 0,
    avg_view_duration_seconds REAL DEFAULT 0,
    avg_percentage_viewed_28d REAL DEFAULT 0,
    engaged_views_28d INTEGER DEFAULT 0,
    videos_added_28d INTEGER DEFAULT 0,
    impressions_28d INTEGER DEFAULT 0,
    ctr_28d REAL DEFAULT 0,
    stayed_to_watch_28d REAL DEFAULT 0,
    unique_viewers_28d INTEGER DEFAULT 0,
    avg_views_per_viewer_28d REAL DEFAULT 0,
    new_viewers_28d INTEGER DEFAULT 0,
    returning_viewers_28d INTEGER DEFAULT 0,
    casual_viewers_28d INTEGER DEFAULT 0,
    regular_viewers_28d INTEGER DEFAULT 0,
    top_topics TEXT,
    audience_demographics TEXT,
    scraped_at TEXT,
    FOREIGN KEY (account_id) REFERENCES cm_accounts(id)
);

CREATE TABLE IF NOT EXISTS cm_schedule_rules (
    id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL UNIQUE,
    max_longs_per_day INTEGER DEFAULT 2,
    max_shorts_per_day INTEGER DEFAULT 6,
    preferred_long_times TEXT,
    preferred_short_times TEXT,
    jitter_minutes INTEGER DEFAULT 30,
    topics TEXT,
    FOREIGN KEY (account_id) REFERENCES cm_accounts(id)
);
"""


class CMDatabase:
    """SQLite-backed storage for Content Manager."""

    def __init__(self, db_path: str):
        self.db_path = db_path
        self._ensure_schema()

    def _ensure_schema(self):
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(_SCHEMA)
            # Migration: add description_append column if it doesn't exist
            cursor = conn.execute("PRAGMA table_info(cm_accounts)")
            columns = [row[1] for row in cursor.fetchall()]
            if "description_append" not in columns:
                conn.execute("ALTER TABLE cm_accounts ADD COLUMN description_append TEXT")
            # Migration: add thumbnail columns to cm_content
            cursor = conn.execute("PRAGMA table_info(cm_content)")
            content_columns = [row[1] for row in cursor.fetchall()]
            thumb_cols = {
                "thumbnail_prompt": "TEXT",
                "thumbnail_path": "TEXT",
                "thumbnail_status": "TEXT DEFAULT 'pending'",
                "thumbnail_options": "TEXT",
            }
            for col, typedef in thumb_cols.items():
                if col not in content_columns:
                    conn.execute(f"ALTER TABLE cm_content ADD COLUMN {col} {typedef}")
            # Migration: add advanced metric columns to cm_channel_analytics
            cursor = conn.execute("PRAGMA table_info(cm_channel_analytics)")
            ca_columns = [row[1] for row in cursor.fetchall()]
            new_cols = {
                "avg_percentage_viewed_28d": "REAL DEFAULT 0",
                "engaged_views_28d": "INTEGER DEFAULT 0",
                "videos_added_28d": "INTEGER DEFAULT 0",
                "impressions_28d": "INTEGER DEFAULT 0",
                "ctr_28d": "REAL DEFAULT 0",
                "stayed_to_watch_28d": "REAL DEFAULT 0",
                "unique_viewers_28d": "INTEGER DEFAULT 0",
                "avg_views_per_viewer_28d": "REAL DEFAULT 0",
                "new_viewers_28d": "INTEGER DEFAULT 0",
                "returning_viewers_28d": "INTEGER DEFAULT 0",
                "casual_viewers_28d": "INTEGER DEFAULT 0",
                "regular_viewers_28d": "INTEGER DEFAULT 0",
            }
            for col, typedef in new_cols.items():
                if col not in ca_columns:
                    conn.execute(f"ALTER TABLE cm_channel_analytics ADD COLUMN {col} {typedef}")
        log.info("Content Manager database ready at %s", self.db_path)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    # -------------------------------------------------------------------
    # Accounts
    # -------------------------------------------------------------------

    def create_account(
        self,
        name: str,
        platform: str = "youtube",
        channel_url: str = "",
        daily_upload_cap: int = 4,
    ) -> str:
        """Create a new platform account. Returns the account ID."""
        account_id = str(uuid.uuid4())[:8]
        now = datetime.now(timezone.utc).isoformat()

        with self._connect() as conn:
            conn.execute(
                """INSERT INTO cm_accounts
                   (id, name, platform, channel_url, daily_upload_cap, status, created_at)
                   VALUES (?, ?, ?, ?, ?, 'disconnected', ?)""",
                (account_id, name, platform, channel_url, daily_upload_cap, now),
            )
            # Create default schedule rules for this account
            rule_id = str(uuid.uuid4())[:8]
            conn.execute(
                """INSERT INTO cm_schedule_rules
                   (id, account_id, preferred_long_times, preferred_short_times, topics)
                   VALUES (?, ?, ?, ?, ?)""",
                (
                    rule_id,
                    account_id,
                    json.dumps(["14:00", "18:00"]),
                    json.dumps(["09:00", "12:00", "15:00", "18:00", "21:00"]),
                    json.dumps([]),
                ),
            )
        log.info("Created account %s: %s (%s)", account_id, name, platform)
        return account_id

    def get_account(self, account_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM cm_accounts WHERE id = ?", (account_id,)
            ).fetchone()
        return dict(row) if row else None

    def get_all_accounts(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM cm_accounts ORDER BY created_at DESC"
            ).fetchall()
        return [dict(r) for r in rows]

    def update_account(self, account_id: str, **kwargs):
        """Update account fields."""
        allowed = {
            "name", "platform", "profile_path", "channel_url",
            "status", "daily_upload_cap", "last_login_at", "description_append",
        }
        fields, values = [], []
        for k, v in kwargs.items():
            if k in allowed:
                fields.append(f"{k} = ?")
                values.append(v)
        if not fields:
            return
        values.append(account_id)
        with self._connect() as conn:
            conn.execute(
                f"UPDATE cm_accounts SET {', '.join(fields)} WHERE id = ?", values
            )

    def delete_account(self, account_id: str):
        with self._connect() as conn:
            conn.execute("DELETE FROM cm_schedule_rules WHERE account_id = ?", (account_id,))
            conn.execute("DELETE FROM cm_accounts WHERE id = ?", (account_id,))
        log.info("Deleted account %s", account_id)

    # -------------------------------------------------------------------
    # Content
    # -------------------------------------------------------------------

    def add_content(
        self,
        file_path: str,
        file_name: str,
        content_type: str,
        source: str,
        duration_seconds: float = 0.0,
        file_size_bytes: int = 0,
    ) -> Optional[str]:
        """Insert a new content item. Returns ID or None if duplicate."""
        content_id = str(uuid.uuid4())[:8]
        now = datetime.now(timezone.utc).isoformat()

        try:
            with self._connect() as conn:
                conn.execute(
                    """INSERT INTO cm_content
                       (id, file_path, file_name, type, source,
                        duration_seconds, file_size_bytes, status, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, 'scanned', ?)""",
                    (
                        content_id, file_path, file_name, content_type,
                        source, duration_seconds, file_size_bytes, now,
                    ),
                )
            log.info("Added content %s: %s (%s)", content_id, file_name, content_type)
            return content_id
        except sqlite3.IntegrityError:
            # Duplicate file_path (UNIQUE constraint)
            return None

    def get_content(self, content_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM cm_content WHERE id = ?", (content_id,)
            ).fetchone()
        return dict(row) if row else None

    def get_all_content(
        self,
        status: Optional[str] = None,
        content_type: Optional[str] = None,
        source: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """List content with optional filters."""
        sql = "SELECT * FROM cm_content WHERE 1=1"
        params: List[Any] = []

        if status:
            sql += " AND status = ?"
            params.append(status)
        if content_type:
            sql += " AND type = ?"
            params.append(content_type)
        if source:
            sql += " AND source = ?"
            params.append(source)

        sql += " ORDER BY created_at DESC"
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def update_content(self, content_id: str, **kwargs):
        """Update content fields."""
        allowed = {
            "status", "transcript", "classification", "metadata",
            "account_id", "scheduled_at", "uploaded_at",
            "youtube_video_id", "error_message",
            "file_path", "file_name",
            "thumbnail_prompt", "thumbnail_path",
            "thumbnail_status", "thumbnail_options",
        }
        fields, values = [], []
        for k, v in kwargs.items():
            if k in allowed:
                fields.append(f"{k} = ?")
                values.append(v)
        if not fields:
            return
        values.append(content_id)
        with self._connect() as conn:
            conn.execute(
                f"UPDATE cm_content SET {', '.join(fields)} WHERE id = ?", values
            )

    def delete_content(self, content_id: str):
        with self._connect() as conn:
            conn.execute("DELETE FROM cm_content WHERE id = ?", (content_id,))
        log.info("Deleted content %s", content_id)

    def content_exists(self, file_path: str) -> bool:
        """Check if a file is already in the inventory."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM cm_content WHERE file_path = ?", (file_path,)
            ).fetchone()
        return row is not None

    def get_unclassified_content(self) -> List[Dict[str, Any]]:
        """Get content that needs AI classification."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM cm_content WHERE status = 'scanned' ORDER BY created_at ASC"
            ).fetchall()
        return [dict(r) for r in rows]

    def get_unscheduled_content(self) -> List[Dict[str, Any]]:
        """Get classified content that hasn't been scheduled yet."""
        with self._connect() as conn:
            rows = conn.execute(
                """SELECT * FROM cm_content
                   WHERE status = 'classified' AND account_id IS NULL
                   ORDER BY created_at ASC"""
            ).fetchall()
        return [dict(r) for r in rows]

    # -------------------------------------------------------------------
    # Upload Jobs
    # -------------------------------------------------------------------

    def create_upload_job(self, content_id: str, account_id: str) -> str:
        """Create a new upload job. Returns job ID."""
        job_id = str(uuid.uuid4())[:8]
        now = datetime.now(timezone.utc).isoformat()

        with self._connect() as conn:
            conn.execute(
                """INSERT INTO cm_upload_jobs
                   (id, content_id, account_id, status, created_at)
                   VALUES (?, ?, ?, 'queued', ?)""",
                (job_id, content_id, account_id, now),
            )
        log.info("Created upload job %s: content=%s account=%s",
                 job_id, content_id, account_id)
        return job_id

    def get_upload_job(self, job_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM cm_upload_jobs WHERE id = ?", (job_id,)
            ).fetchone()
        return dict(row) if row else None

    def get_upload_jobs(
        self, status: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        sql = "SELECT * FROM cm_upload_jobs"
        params: List[Any] = []
        if status:
            sql += " WHERE status = ?"
            params.append(status)
        sql += " ORDER BY created_at ASC"
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def get_next_queued_job(self) -> Optional[Dict[str, Any]]:
        """Get the next job to process."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM cm_upload_jobs WHERE status = 'queued' ORDER BY created_at ASC LIMIT 1"
            ).fetchone()
        return dict(row) if row else None

    def update_upload_job(self, job_id: str, **kwargs):
        """Update upload job fields."""
        allowed = {
            "status", "current_step", "last_success_step",
            "retry_count", "artifact_path", "error_message",
            "started_at", "completed_at",
        }
        fields, values = [], []
        for k, v in kwargs.items():
            if k in allowed:
                fields.append(f"{k} = ?")
                values.append(v)
        if not fields:
            return
        values.append(job_id)
        with self._connect() as conn:
            conn.execute(
                f"UPDATE cm_upload_jobs SET {', '.join(fields)} WHERE id = ?", values
            )

    def get_needs_action_jobs(self) -> List[Dict[str, Any]]:
        """Get jobs that need human intervention."""
        with self._connect() as conn:
            rows = conn.execute(
                """SELECT * FROM cm_upload_jobs
                   WHERE status IN ('needs_login', 'needs_captcha', 'needs_2fa', 'ui_changed')
                   ORDER BY created_at ASC"""
            ).fetchall()
        return [dict(r) for r in rows]

    # -------------------------------------------------------------------
    # Analytics
    # -------------------------------------------------------------------

    def add_analytics(self, content_id: str, youtube_video_id: str, **metrics) -> str:
        """Insert an analytics snapshot."""
        analytics_id = str(uuid.uuid4())[:8]
        now = datetime.now(timezone.utc).isoformat()

        with self._connect() as conn:
            conn.execute(
                """INSERT INTO cm_analytics
                   (id, content_id, youtube_video_id, views, watch_time_hours,
                    avg_view_duration_seconds, avg_percentage_viewed, ctr,
                    likes, comments, subscribers_gained, scraped_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    analytics_id, content_id, youtube_video_id,
                    metrics.get("views", 0),
                    metrics.get("watch_time_hours", 0),
                    metrics.get("avg_view_duration_seconds", 0),
                    metrics.get("avg_percentage_viewed", 0),
                    metrics.get("ctr", 0),
                    metrics.get("likes", 0),
                    metrics.get("comments", 0),
                    metrics.get("subscribers_gained", 0),
                    now,
                ),
            )
        return analytics_id

    def get_analytics(self, content_id: str) -> List[Dict[str, Any]]:
        """Get all analytics snapshots for a content item."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM cm_analytics WHERE content_id = ? ORDER BY scraped_at DESC",
                (content_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    # -------------------------------------------------------------------
    # Channel Analytics
    # -------------------------------------------------------------------

    def upsert_channel_analytics(self, account_id: str, **metrics) -> str:
        """Insert or update channel-level analytics for an account."""
        now = datetime.now(timezone.utc).isoformat()
        # Check if entry exists
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT id FROM cm_channel_analytics WHERE account_id = ?",
                (account_id,),
            ).fetchone()
            if existing:
                allowed = {
                    "subscribers", "total_views", "views_28d",
                    "watch_time_hours_28d", "subscribers_28d",
                    "avg_view_duration_seconds", "avg_percentage_viewed_28d",
                    "engaged_views_28d", "videos_added_28d",
                    "impressions_28d", "ctr_28d", "stayed_to_watch_28d",
                    "unique_viewers_28d", "avg_views_per_viewer_28d",
                    "new_viewers_28d", "returning_viewers_28d",
                    "casual_viewers_28d", "regular_viewers_28d",
                    "top_topics", "audience_demographics",
                }
                fields, values = ["scraped_at = ?"], [now]
                for k, v in metrics.items():
                    if k in allowed:
                        if isinstance(v, (list, dict)):
                            v = json.dumps(v)
                        fields.append(f"{k} = ?")
                        values.append(v)
                values.append(account_id)
                conn.execute(
                    f"UPDATE cm_channel_analytics SET {', '.join(fields)} WHERE account_id = ?",
                    values,
                )
                return existing["id"]
            else:
                analytics_id = str(uuid.uuid4())[:8]
                top_topics = metrics.get("top_topics", [])
                if isinstance(top_topics, list):
                    top_topics = json.dumps(top_topics)
                demographics = metrics.get("audience_demographics", {})
                if isinstance(demographics, dict):
                    demographics = json.dumps(demographics)
                conn.execute(
                    """INSERT INTO cm_channel_analytics
                       (id, account_id, subscribers, total_views, views_28d,
                        watch_time_hours_28d, subscribers_28d,
                        avg_view_duration_seconds, avg_percentage_viewed_28d,
                        engaged_views_28d, videos_added_28d,
                        impressions_28d, ctr_28d, stayed_to_watch_28d,
                        unique_viewers_28d, avg_views_per_viewer_28d,
                        new_viewers_28d, returning_viewers_28d,
                        casual_viewers_28d, regular_viewers_28d,
                        top_topics, audience_demographics, scraped_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        analytics_id, account_id,
                        metrics.get("subscribers", 0),
                        metrics.get("total_views", 0),
                        metrics.get("views_28d", 0),
                        metrics.get("watch_time_hours_28d", 0),
                        metrics.get("subscribers_28d", 0),
                        metrics.get("avg_view_duration_seconds", 0),
                        metrics.get("avg_percentage_viewed_28d", 0),
                        metrics.get("engaged_views_28d", 0),
                        metrics.get("videos_added_28d", 0),
                        metrics.get("impressions_28d", 0),
                        metrics.get("ctr_28d", 0),
                        metrics.get("stayed_to_watch_28d", 0),
                        metrics.get("unique_viewers_28d", 0),
                        metrics.get("avg_views_per_viewer_28d", 0),
                        metrics.get("new_viewers_28d", 0),
                        metrics.get("returning_viewers_28d", 0),
                        metrics.get("casual_viewers_28d", 0),
                        metrics.get("regular_viewers_28d", 0),
                        top_topics, demographics, now,
                    ),
                )
                return analytics_id

    def get_channel_analytics(self, account_id: str) -> Optional[Dict[str, Any]]:
        """Get the latest channel analytics for an account."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM cm_channel_analytics WHERE account_id = ? ORDER BY scraped_at DESC LIMIT 1",
                (account_id,),
            ).fetchone()
        if not row:
            return None
        d = dict(row)
        for key in ("top_topics", "audience_demographics"):
            if d.get(key):
                try:
                    d[key] = json.loads(d[key])
                except (json.JSONDecodeError, TypeError):
                    d[key] = []
        return d

    def get_all_channel_analytics(self) -> List[Dict[str, Any]]:
        """Get the latest channel analytics for all accounts."""
        with self._connect() as conn:
            rows = conn.execute(
                """SELECT ca.* FROM cm_channel_analytics ca
                   INNER JOIN (
                       SELECT account_id, MAX(scraped_at) as max_scraped
                       FROM cm_channel_analytics GROUP BY account_id
                   ) latest ON ca.account_id = latest.account_id
                   AND ca.scraped_at = latest.max_scraped"""
            ).fetchall()
        results = []
        for row in rows:
            d = dict(row)
            for key in ("top_topics", "audience_demographics"):
                if d.get(key):
                    try:
                        d[key] = json.loads(d[key])
                    except (json.JSONDecodeError, TypeError):
                        d[key] = []
            results.append(d)
        return results

    # -------------------------------------------------------------------
    # Schedule Rules
    # -------------------------------------------------------------------

    def get_schedule_rules(self, account_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM cm_schedule_rules WHERE account_id = ?", (account_id,)
            ).fetchone()
        if not row:
            return None
        d = dict(row)
        # Parse JSON fields
        for key in ("preferred_long_times", "preferred_short_times", "topics"):
            if d.get(key):
                try:
                    d[key] = json.loads(d[key])
                except (json.JSONDecodeError, TypeError):
                    d[key] = []
        return d

    def update_schedule_rules(self, account_id: str, **kwargs):
        """Update schedule rules for an account."""
        allowed = {
            "max_longs_per_day", "max_shorts_per_day",
            "preferred_long_times", "preferred_short_times",
            "jitter_minutes", "topics",
        }
        fields, values = [], []
        for k, v in kwargs.items():
            if k in allowed:
                fields.append(f"{k} = ?")
                # JSON-encode list fields
                if k in ("preferred_long_times", "preferred_short_times", "topics"):
                    values.append(json.dumps(v) if isinstance(v, list) else v)
                else:
                    values.append(v)
        if not fields:
            return
        values.append(account_id)
        with self._connect() as conn:
            conn.execute(
                f"UPDATE cm_schedule_rules SET {', '.join(fields)} WHERE account_id = ?",
                values,
            )

    # -------------------------------------------------------------------
    # Scheduling helpers
    # -------------------------------------------------------------------

    def count_assigned_content(self, account_id: str) -> int:
        """Count total content assigned to an account (scheduled + uploading + uploaded)."""
        with self._connect() as conn:
            row = conn.execute(
                """SELECT COUNT(*) as cnt FROM cm_content
                   WHERE account_id = ? AND status IN ('scheduled', 'uploading', 'uploaded')""",
                (account_id,),
            ).fetchone()
        return row["cnt"] if row else 0

    def get_video_analytics_by_account(self) -> Dict[str, List[Dict[str, Any]]]:
        """Get per-video analytics grouped by account_id.

        Joins cm_analytics with cm_content to get performance data
        per account, used for building topic×channel performance matrix.

        Returns:
            {account_id: [{content_id, file_name, topic, type, views, ctr,
                           avg_percentage_viewed, uploaded_at, ...}]}
        """
        with self._connect() as conn:
            rows = conn.execute(
                """SELECT
                       a.content_id,
                       a.views,
                       a.watch_time_hours,
                       a.avg_view_duration_seconds,
                       a.avg_percentage_viewed,
                       a.ctr,
                       a.likes,
                       a.comments,
                       a.subscribers_gained,
                       a.scraped_at,
                       c.file_name,
                       c.type,
                       c.classification,
                       c.account_id,
                       c.uploaded_at
                   FROM cm_analytics a
                   INNER JOIN cm_content c ON a.content_id = c.id
                   WHERE c.account_id IS NOT NULL
                   ORDER BY c.account_id, a.scraped_at DESC"""
            ).fetchall()

        result: Dict[str, List[Dict[str, Any]]] = {}
        seen: set = set()  # dedupe: keep latest analytics per content_id
        for row in rows:
            d = dict(row)
            account_id = d.pop("account_id")
            content_id = d["content_id"]
            key = f"{account_id}:{content_id}"
            if key in seen:
                continue
            seen.add(key)

            # Parse topic from classification JSON
            topic = "other"
            if d.get("classification"):
                try:
                    cls = json.loads(d["classification"])
                    topic = cls.get("topic", "other")
                except (json.JSONDecodeError, TypeError):
                    pass
            d["topic"] = topic
            del d["classification"]

            result.setdefault(account_id, []).append(d)
        return result

    def count_uploads_today(self, account_id: str, content_type: str) -> int:
        """Count how many items of given type are scheduled/uploaded today for an account."""
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        with self._connect() as conn:
            row = conn.execute(
                """SELECT COUNT(*) as cnt FROM cm_content
                   WHERE account_id = ? AND type = ?
                   AND (scheduled_at LIKE ? OR uploaded_at LIKE ?)
                   AND status IN ('scheduled', 'uploading', 'uploaded')""",
                (account_id, content_type, f"{today}%", f"{today}%"),
            ).fetchone()
        return row["cnt"] if row else 0
