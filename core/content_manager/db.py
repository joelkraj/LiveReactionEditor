"""
SQLite database for Content Manager.

Stores content inventory, accounts, upload jobs, analytics, and scheduling rules.
Database lives at {workspace}/lre.db (shared with Shorts Factory).
"""

import sqlite3
import uuid
import json
import logging
import os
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
    cross_post_results TEXT,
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

CREATE TABLE IF NOT EXISTS cm_api_usage (
    id TEXT PRIMARY KEY,
    timestamp TEXT NOT NULL,
    provider TEXT NOT NULL,
    model_used TEXT NOT NULL,
    task TEXT NOT NULL,
    caller TEXT,
    tokens_in INTEGER DEFAULT 0,
    tokens_out INTEGER DEFAULT 0,
    est_cost_usd REAL DEFAULT 0,
    latency_ms INTEGER DEFAULT 0,
    success INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS cm_system_logs (
    id TEXT PRIMARY KEY,
    timestamp TEXT NOT NULL,
    level TEXT NOT NULL,
    source TEXT,
    message TEXT,
    details TEXT
);


CREATE TABLE IF NOT EXISTS cm_research_blacklist (
    source_url TEXT PRIMARY KEY,
    source_channel TEXT,
    reason TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS cm_research_runs (
    id TEXT PRIMARY KEY,
    mode TEXT NOT NULL,                  -- 'longform' or 'shorts'
    status TEXT DEFAULT 'running',       -- running, completed, failed
    account_id TEXT,                     -- target account for this run
    query_terms TEXT,                    -- JSON array of search queries used
    quota INTEGER DEFAULT 20,
    candidates_found INTEGER DEFAULT 0,
    candidates_approved INTEGER DEFAULT 0,
    error_message TEXT,
    started_at TEXT,
    completed_at TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (account_id) REFERENCES cm_accounts(id)
);

CREATE TABLE IF NOT EXISTS cm_research_candidates (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    source_url TEXT NOT NULL,
    source_platform TEXT DEFAULT 'youtube',  -- youtube, tiktok, instagram
    source_title TEXT,
    source_channel TEXT,
    source_views INTEGER DEFAULT 0,
    source_duration_seconds REAL DEFAULT 0,
    source_published_at TEXT,
    channel_avg_views INTEGER DEFAULT 0,
    outlier_multiplier REAL DEFAULT 1.0,
    goldilocks_score REAL DEFAULT 0,         -- composite score for ranking
    gemini_brief TEXT,                       -- JSON: reaction_angle, pause_timestamps, thumbnail_text
    target_account_id TEXT,
    status TEXT DEFAULT 'discovered',        -- discovered, briefed, approved, queued, swipe_file_ready, rejected, skipped, reacted
    content_id TEXT,                          -- FK to cm_content after reaction is produced
    created_at TEXT NOT NULL,
    FOREIGN KEY (run_id) REFERENCES cm_research_runs(id),
    FOREIGN KEY (target_account_id) REFERENCES cm_accounts(id),
    FOREIGN KEY (content_id) REFERENCES cm_content(id)
);

CREATE TABLE IF NOT EXISTS cm_research_feedback (
    id TEXT PRIMARY KEY,
    candidate_id TEXT NOT NULL,
    content_id TEXT,                          -- FK to cm_content if reaction was produced
    feedback_type TEXT NOT NULL,              -- approved, rejected, skipped, reacted
    performance_views INTEGER,               -- backfilled after upload + analytics scrape
    notes TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (candidate_id) REFERENCES cm_research_candidates(id),
    FOREIGN KEY (content_id) REFERENCES cm_content(id)
);

CREATE TABLE IF NOT EXISTS cm_research_sessions (
    id TEXT PRIMARY KEY,
    session_type TEXT NOT NULL,               -- research_longform, research_shorts
    marker_file_path TEXT,
    video_file_path TEXT,
    candidate_count INTEGER DEFAULT 0,
    kept_count INTEGER DEFAULT 0,
    skipped_count INTEGER DEFAULT 0,
    status TEXT DEFAULT 'recording',          -- recording, slicing, completed, failed
    error_message TEXT,
    started_at TEXT,
    completed_at TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS cm_reactor_watchlist (
    id TEXT PRIMARY KEY,
    handle TEXT NOT NULL UNIQUE,              -- e.g. @penguinz0
    name TEXT NOT NULL,
    pillar TEXT NOT NULL,                     -- generalist, drama, tech, culture
    status TEXT DEFAULT 'active',             -- active, paused
    last_scanned_at TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS cm_vip_source_channels (
    id TEXT PRIMARY KEY,
    channel_id TEXT NOT NULL UNIQUE,          -- YouTube channel ID
    channel_name TEXT NOT NULL,
    channel_url TEXT,
    discovered_via TEXT,                      -- reactor handle or 'manual'
    hit_count INTEGER DEFAULT 1,
    last_hit_at TEXT,
    created_at TEXT NOT NULL
);
"""


class CMDatabase:
    """SQLite-backed storage for Content Manager."""

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path or os.getenv("LRE_DB_PATH", "lre.db")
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
            # Migration: add advanced metrics to candidate bank
            cursor = conn.execute("PRAGMA table_info(cm_research_candidates)")
            rc_columns = [row[1] for row in cursor.fetchall()]
            rc_new_cols = {
                "category": "TEXT",
                "last_seen_at": "TEXT",
                "source_channel_url": "TEXT",
                "likes": "INTEGER DEFAULT 0",
                "comments": "INTEGER DEFAULT 0",
                "controversy_score": "REAL DEFAULT 0",
                "trigger_score": "REAL DEFAULT 0",
                "reaction_potential": "INTEGER DEFAULT 0",
            }
            for col, typedef in rc_new_cols.items():
                if col not in rc_columns:
                    conn.execute(f"ALTER TABLE cm_research_candidates ADD COLUMN {col} {typedef}")

        # Seed Tier-1 reactors if watchlist is empty
        self._seed_tier1_reactors()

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

    def list_accounts(self) -> List[Dict[str, Any]]:
        """Alias for get_all_accounts() for compatibility."""
        return self.get_all_accounts()

    def get_source_mapping(self, source_channel: str) -> Optional[str]:
        """Get preferred account_id for a source channel (case-insensitive partial match)."""
        with self._connect() as conn:
            # Case-insensitive partial match (e.g., "Corey Eyring" matches "Corey Eyrings")
            row = conn.execute(
                "SELECT preferred_account_id FROM cm_source_mappings WHERE LOWER(?) LIKE '%' || LOWER(source_channel) || '%'",
                (source_channel,)
            ).fetchone()
        return row[0] if row else None

    def get_account_upload_count_today(self, account_id: str) -> int:
        """Get number of uploads today for an account."""
        from datetime import datetime, timezone
        today = datetime.now(timezone.utc).date().isoformat()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) FROM cm_content WHERE account_id = ? AND DATE(uploaded_at) = ?",
                (account_id, today)
            ).fetchone()
        return row[0] if row else 0

    def get_account_available_capacity(self, account_id: str) -> int:
        """Get remaining upload capacity for today."""
        account = self.get_account(account_id)
        if not account:
            return 0
        daily_cap = account.get("daily_upload_cap", 10)
        uploaded_today = self.get_account_upload_count_today(account_id)
        return max(0, daily_cap - uploaded_today)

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

    # -------------------------------------------------------------------
    # Research Runs
    # -------------------------------------------------------------------

    def create_research_run(
        self,
        mode: str,
        account_id: Optional[str] = None,
        query_terms: Optional[List[str]] = None,
        quota: int = 20,
    ) -> str:
        """Create a new research run. Returns run ID."""
        run_id = str(uuid.uuid4())[:8]
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO cm_research_runs
                   (id, mode, status, account_id, query_terms, quota, started_at, created_at)
                   VALUES (?, ?, 'running', ?, ?, ?, ?, ?)""",
                (
                    run_id, mode, account_id,
                    json.dumps(query_terms or []),
                    quota, now, now,
                ),
            )
        log.info("Created research run %s: mode=%s quota=%d", run_id, mode, quota)
        return run_id

    def get_research_run(self, run_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM cm_research_runs WHERE id = ?", (run_id,)
            ).fetchone()
        if not row:
            return None
        d = dict(row)
        if d.get("query_terms"):
            try:
                d["query_terms"] = json.loads(d["query_terms"])
            except (json.JSONDecodeError, TypeError):
                d["query_terms"] = []
        return d

    def list_research_runs(
        self, mode: Optional[str] = None, limit: int = 20
    ) -> List[Dict[str, Any]]:
        sql = "SELECT * FROM cm_research_runs WHERE 1=1"
        params: List[Any] = []
        if mode:
            sql += " AND mode = ?"
            params.append(mode)
        sql += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        results = []
        for row in rows:
            d = dict(row)
            if d.get("query_terms"):
                try:
                    d["query_terms"] = json.loads(d["query_terms"])
                except (json.JSONDecodeError, TypeError):
                    d["query_terms"] = []
            results.append(d)
        return results

    def update_research_run(self, run_id: str, **kwargs):
        allowed = {
            "status", "candidates_found", "candidates_approved",
            "error_message", "completed_at",
        }
        fields, values = [], []
        for k, v in kwargs.items():
            if k in allowed:
                fields.append(f"{k} = ?")
                values.append(v)
        if not fields:
            return
        values.append(run_id)
        with self._connect() as conn:
            conn.execute(
                f"UPDATE cm_research_runs SET {', '.join(fields)} WHERE id = ?",
                values,
            )

    # -------------------------------------------------------------------
    # Research Candidates
    # -------------------------------------------------------------------

    def upsert_research_candidate(
        self,
        run_id: str,
        source_url: str,
        source_platform: str = "youtube",
        source_title: str = "",
        source_channel: str = "",
        source_views: int = 0,
        source_duration_seconds: float = 0.0,
        source_published_at: str = "",
        channel_avg_views: int = 0,
        outlier_multiplier: float = 1.0,
        goldilocks_score: float = 0.0,
        target_account_id: Optional[str] = None,
        category: Optional[str] = None,
        source_channel_url: Optional[str] = None,
        likes: int = 0,
        comments: int = 0,
        controversy_score: float = 0.0,
        trigger_score: float = 0.0,
        status: str = "discovered",
    ) -> str:
        """Insert or update a research candidate. Returns candidate ID."""
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            # Check for existing URL
            existing = conn.execute(
                "SELECT id, status FROM cm_research_candidates WHERE source_url = ?",
                (source_url,)
            ).fetchone()

            if not existing:
                # Check Blacklist before inserting new
                # Blacklist entries are like "blacklist:ludwig" - extract keyword and check channel name
                source_channel_lower = source_channel.lower()
                if source_channel_lower:
                    # Get all blacklist keywords
                    bl_entries = conn.execute("SELECT source_url FROM cm_research_blacklist").fetchall()
                    for bl in bl_entries:
                        keyword = bl[0].lower().replace("blacklist:", "")
                        if keyword in source_channel_lower:
                            return "blacklisted"

            if existing:
                # If already rejected (legacy soft-delete check), DO NOT resurrect it.
                if existing["status"] == "rejected":
                    return existing["id"]

                # Update existing record
                candidate_id = existing["id"]
                conn.execute(
                    """UPDATE cm_research_candidates SET
                        source_views = ?,
                        outlier_multiplier = ?,
                        goldilocks_score = ?,
                        last_seen_at = ?,
                        category = COALESCE(?, category),
                        source_channel_url = COALESCE(?, source_channel_url),
                        likes = ?,
                        comments = ?,
                        controversy_score = ?,
                        trigger_score = ?,
                        status = CASE WHEN status = 'discovered' THEN ? ELSE status END
                    WHERE id = ?""",
                    (source_views, outlier_multiplier, goldilocks_score, now,
                     category, source_channel_url,
                     likes, comments, controversy_score, trigger_score,
                     status, candidate_id)
                )
                return candidate_id
            else:
                # Insert new record
                candidate_id = str(uuid.uuid4())[:8]
                conn.execute(
                    """INSERT INTO cm_research_candidates
                       (id, run_id, source_url, source_platform, source_title,
                        source_channel, source_views, source_duration_seconds,
                        source_published_at, channel_avg_views, outlier_multiplier,
                        goldilocks_score, target_account_id, status, created_at,
                        last_seen_at, category, source_channel_url,
                        likes, comments, controversy_score, trigger_score)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                               ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        candidate_id, run_id, source_url, source_platform,
                        source_title, source_channel, source_views,
                        source_duration_seconds, source_published_at,
                        channel_avg_views, outlier_multiplier, goldilocks_score,
                        target_account_id, status, now, now, category, source_channel_url,
                        likes, comments, controversy_score, trigger_score
                    ),
                )
                return candidate_id

    def purge_stale_candidates(self, max_age_days: int = 14, max_unseen_days: int = 7) -> int:
        """
        Hard Delete candidates that are old or haven't been seen in recent scrapes.
        Purges ALL candidates regardless of status.
        """
        with self._connect() as conn:
            # Simple Hard Delete
            cursor = conn.execute(
                """DELETE FROM cm_research_candidates
                   WHERE (
                       julianday('now') - julianday(created_at) > ?
                       OR
                       julianday('now') - julianday(COALESCE(last_seen_at, created_at)) > ?
                   )""",
                (max_age_days, max_unseen_days)
            )
            count = cursor.rowcount

        if count > 0:
            log.info("Purged %d stale research candidates", count)
        return count

    def get_stale_candidates(
        self,
        mode: str = "longform",
        stale_hours: int = 24,
        limit: int = 500,
    ) -> List[Dict[str, Any]]:
        """
        Get candidates whose metrics are stale (last_seen_at older than stale_hours).
        Used by refresh_bank() to re-enrich and re-score.
        """
        with self._connect() as conn:
            # Determine duration range based on mode
            if mode == "shorts":
                dur_min, dur_max = 0, 65
            else:
                dur_min, dur_max = 180, 1200

            rows = conn.execute(
                """SELECT * FROM cm_research_candidates
                   WHERE status IN ('discovered', 'briefed')
                   AND source_duration_seconds BETWEEN ? AND ?
                   AND julianday('now') - julianday(COALESCE(last_seen_at, created_at)) > ?
                   ORDER BY source_views DESC
                   LIMIT ?""",
                (dur_min, dur_max, stale_hours / 24.0, limit)
            ).fetchall()
            return [dict(r) for r in rows]

    def get_research_candidate(self, candidate_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM cm_research_candidates WHERE id = ?", (candidate_id,)
            ).fetchone()
        if not row:
            return None
        d = dict(row)
        if d.get("gemini_brief"):
            try:
                d["gemini_brief"] = json.loads(d["gemini_brief"])
            except (json.JSONDecodeError, TypeError):
                d["gemini_brief"] = {}
        return d

    def list_research_candidates(
        self,
        run_id: Optional[str] = None,
        status: Optional[str] = None,
        target_account_id: Optional[str] = None,
        min_outlier: Optional[float] = None,
        min_views: Optional[int] = None,
        max_age_days: Optional[int] = None,
        mode: Optional[str] = None,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        """List candidates with optional filters including recency."""
        sql = "SELECT c.* FROM cm_research_candidates c"
        joins = []
        where = ["1=1"]
        params: List[Any] = []

        if mode:
            joins.append("JOIN cm_research_runs r ON c.run_id = r.id")
            where.append("r.mode = ?")
            params.append(mode)

        if run_id:
            where.append("c.run_id = ?")
            params.append(run_id)
        if status:
            where.append("c.status = ?")
            params.append(status)
        else:
            # Default: Hide rejected and skipped unless specifically requested
            where.append("c.status NOT IN ('rejected', 'skipped')")
        if target_account_id:
            where.append("c.target_account_id = ?")
            params.append(target_account_id)
        if min_outlier is not None:
            where.append("c.outlier_multiplier >= ?")
            params.append(min_outlier)
        if min_views is not None:
            where.append("c.source_views >= ?")
            params.append(min_views)
        if max_age_days is not None:
            # Filter by source_published_at (publication date of the video)
            # Handle both YYYY-MM-DD and YYYYMMDD formats
            # ALso include NULL/Empty dates so we don't hide enriched candidates awaiting metadata
            where.append("""(
                (c.source_published_at IS NULL OR c.source_published_at = '')
                OR
                (julianday('now') - julianday(
                    CASE 
                        WHEN instr(c.source_published_at, '-') > 0 THEN c.source_published_at
                        WHEN length(c.source_published_at) = 8 THEN 
                            substr(c.source_published_at, 1, 4) || '-' || 
                            substr(c.source_published_at, 5, 2) || '-' || 
                            substr(c.source_published_at, 7, 2)
                        ELSE c.source_published_at
                    END
                ) <= ?)
            )""")
            params.append(max_age_days)

        sql += " " + " ".join(joins) if joins else ""
        sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY c.source_views DESC, c.goldilocks_score DESC LIMIT ?"
        params.append(limit)

        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        results = []
        for row in rows:
            d = dict(row)
            if d.get("gemini_brief"):
                try:
                    d["gemini_brief"] = json.loads(d["gemini_brief"])
                except (json.JSONDecodeError, TypeError):
                    d["gemini_brief"] = {}
            results.append(d)
        return results

    def update_research_candidate(self, candidate_id: str, **kwargs):
        allowed = {
            "status", "gemini_brief", "goldilocks_score",
            "outlier_multiplier", "content_id", "target_account_id",
            "likes", "comments", "controversy_score", "trigger_score",
            "reaction_potential",
        }
        fields, values = [], []
        for k, v in kwargs.items():
            if k in allowed:
                fields.append(f"{k} = ?")
                if k == "gemini_brief" and isinstance(v, dict):
                    values.append(json.dumps(v))
                else:
                    values.append(v)
        if not fields:
            return
        values.append(candidate_id)
        with self._connect() as conn:
            conn.execute(
                f"UPDATE cm_research_candidates SET {', '.join(fields)} WHERE id = ?",
                values,
            )

    def approve_research_candidate(self, candidate_id: str) -> bool:
        """Move candidate to 'approved' status. Returns True if updated."""
        with self._connect() as conn:
            cursor = conn.execute(
                """UPDATE cm_research_candidates SET status = 'approved'
                   WHERE id = ? AND status IN ('discovered', 'briefed')""",
                (candidate_id,),
            )
        if cursor.rowcount > 0:
            self.add_research_feedback(candidate_id, "approved")
            return True
        return False

    def reject_research_candidate(self, candidate_id: str, notes: str = "") -> bool:
        """
        Reject candidate: Add to blacklist, then Hard Delete.
        Keeps DB clean but prevents re-discovery.
        """
        with self._connect() as conn:
            # 1. Get candidate info to blacklist
            row = conn.execute(
                "SELECT source_url, source_channel FROM cm_research_candidates WHERE id = ?",
                (candidate_id,)
            ).fetchone()
            
            if row:
                now = datetime.now(timezone.utc).isoformat()
                # Insert into blacklist (ignore if already there)
                conn.execute(
                    """INSERT OR IGNORE INTO cm_research_blacklist 
                       (source_url, source_channel, reason, created_at)
                       VALUES (?, ?, ?, ?)""",
                    (row["source_url"], row["source_channel"], notes or "rejected", now)
                )

            # 2. Hard Delete
            conn.execute("DELETE FROM cm_research_feedback WHERE candidate_id = ?", (candidate_id,))
            cursor = conn.execute(
                "DELETE FROM cm_research_candidates WHERE id = ?",
                (candidate_id,),
            )
            
        return cursor.rowcount > 0

    def delete_research_candidate(self, candidate_id: str) -> bool:
        """Permanently delete a candidate (Hard Delete)."""
        with self._connect() as conn:
            conn.execute("DELETE FROM cm_research_feedback WHERE candidate_id = ?", (candidate_id,))
            cursor = conn.execute(
                "DELETE FROM cm_research_candidates WHERE id = ?",
                (candidate_id,),
            )
        return cursor.rowcount > 0

    def reject_unchecked_candidates(self, run_id: str) -> int:
        """Delete all candidates from a run that are still 'discovered' (never AI-checked).
        
        Called after Phase 5 to ensure only AI-scored candidates remain in the UI.
        Returns count of deleted candidates.
        """
        with self._connect() as conn:
            # First delete feedback for those candidates
            conn.execute(
                """DELETE FROM cm_research_feedback 
                   WHERE candidate_id IN (
                       SELECT id FROM cm_research_candidates 
                       WHERE run_id = ? AND status = 'discovered'
                   )""",
                (run_id,),
            )
            cursor = conn.execute(
                """DELETE FROM cm_research_candidates 
                   WHERE run_id = ? AND status = 'discovered'""",
                (run_id,),
            )
        return cursor.rowcount

    def queue_research_candidate(self, candidate_id: str, queue_status: str = "queued") -> bool:
        """Move approved candidate to queued or swipe_file_ready. Returns True if updated."""
        with self._connect() as conn:
            cursor = conn.execute(
                """UPDATE cm_research_candidates SET status = ?
                   WHERE id = ? AND status = 'approved'""",
                (queue_status, candidate_id),
            )
        return cursor.rowcount > 0

    def candidate_url_exists(self, source_url: str, run_id: Optional[str] = None) -> bool:
        """Check if a URL already exists as a candidate (optionally within a run)."""
        with self._connect() as conn:
            if run_id:
                row = conn.execute(
                    "SELECT 1 FROM cm_research_candidates WHERE source_url = ? AND run_id = ?",
                    (source_url, run_id),
                ).fetchone()
            else:
                row = conn.execute(
                    "SELECT 1 FROM cm_research_candidates WHERE source_url = ?",
                    (source_url,),
                ).fetchone()
        return row is not None

    # Blacklist Management
    def add_blacklist_entry(self, source_url: str, source_channel: str = "", reason: str = "") -> bool:
        """Add an entry to the research blacklist."""
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            try:
                conn.execute(
                    """INSERT INTO cm_research_blacklist (source_url, source_channel, reason, created_at)
                       VALUES (?, ?, ?, ?)""",
                    (source_url, source_channel, reason, now),
                )
                return True
            except Exception:
                return False

    def remove_blacklist_entry(self, source_url: str) -> bool:
        """Remove an entry from the research blacklist."""
        with self._connect() as conn:
            cursor = conn.execute(
                "DELETE FROM cm_research_blacklist WHERE source_url = ?",
                (source_url,),
            )
        return cursor.rowcount > 0

    def list_blacklist(self, limit: int = 100) -> List[Dict[str, Any]]:
        """List all blacklist entries."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM cm_research_blacklist ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def initialize_blacklist(self) -> int:
        """Initialize blacklist with default alt account entries if empty."""
        # Check if blacklist is empty
        existing = self.list_blacklist(limit=1)
        if existing:
            return 0  # Already initialized

        # Default alt account blacklist entries
        default_entries = [
            ("ludwig", "Alt account: Ludwig VODs/Clips"),
            ("ludwig vods", "Alt account: Ludwig VODs"),
            ("ludwig clips", "Alt account: Ludwig Clips"),
            ("ludwig react", "Alt account: Ludwig React"),
            ("joe bart", "Alt account: Joe Bart VODs/Clips"),
            ("joe bart vods", "Alt account: Joe Bart VODs"),
            ("joe bart clips", "Alt account: Joe Bart Clips"),
            ("atrioc", "Alt account: Atrioc VODs/Clips"),
            ("atrioc vods", "Alt account: Atrioc VODs"),
            ("atrioc clips", "Alt account: Atrioc Clips"),
            ("oompa", "Alt account: OompaTV"),
            ("oompatv", "Alt account: OompaTV"),
            ("oompa vods", "Alt account: Oompa VODs"),
            ("oompa clips", "Alt account: Oompa Clips"),
            ("sour boys", "Alt account: Sour Boys"),
            ("sourboys", "Alt account: Sour Boys"),
            ("sour boys vods", "Alt account: Sour Boys VODs"),
            ("trilly", "Alt account: Trilly"),
            ("trill", "Alt account: Trill"),
            ("trill talks", "Alt account: Trill Talks"),
            ("trilltalkseverything", "Alt account: TrillTalksEverything"),
            ("trill vods", "Alt account: Trill VODs"),
            ("trill clips", "Alt account: Trill Clips"),
        ]

        count = 0
        now = datetime.now(timezone.utc).isoformat()
        for source_channel, reason in default_entries:
            self.add_blacklist_entry(
                source_url=f"blacklist:{source_channel}",
                source_channel=source_channel,
                reason=reason,
            )
            count += 1

        log.info("Initialized blacklist with %d default entries", count)
        return count

    # -------------------------------------------------------------------
    # Research Feedback
    # -------------------------------------------------------------------

    def add_research_feedback(
        self,
        candidate_id: str,
        feedback_type: str,
        content_id: Optional[str] = None,
        performance_views: Optional[int] = None,
        notes: str = "",
    ) -> str:
        """Log a feedback event for a candidate."""
        feedback_id = str(uuid.uuid4())[:8]
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO cm_research_feedback
                   (id, candidate_id, content_id, feedback_type,
                    performance_views, notes, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    feedback_id, candidate_id, content_id,
                    feedback_type, performance_views, notes, now,
                ),
            )
        return feedback_id

    def get_research_feedback(
        self, candidate_id: Optional[str] = None, limit: int = 50
    ) -> List[Dict[str, Any]]:
        sql = "SELECT * FROM cm_research_feedback WHERE 1=1"
        params: List[Any] = []
        if candidate_id:
            sql += " AND candidate_id = ?"
            params.append(candidate_id)
        sql += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def backfill_feedback_views(self, candidate_id: str, views: int):
        """Backfill performance_views on the most recent 'reacted' feedback."""
        with self._connect() as conn:
            conn.execute(
                """UPDATE cm_research_feedback SET performance_views = ?
                   WHERE candidate_id = ? AND feedback_type = 'reacted'
                   ORDER BY created_at DESC LIMIT 1""",
                (views, candidate_id),
            )

    # -------------------------------------------------------------------
    # Research Sessions
    # -------------------------------------------------------------------

    def create_research_session(
        self,
        session_type: str,
        marker_file_path: str = "",
        video_file_path: str = "",
    ) -> str:
        """Create a research recording session. Returns session ID."""
        session_id = str(uuid.uuid4())[:8]
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO cm_research_sessions
                   (id, session_type, marker_file_path, video_file_path,
                    status, started_at, created_at)
                   VALUES (?, ?, ?, ?, 'recording', ?, ?)""",
                (session_id, session_type, marker_file_path, video_file_path, now, now),
            )
        log.info("Created research session %s: %s", session_id, session_type)
        return session_id

    def get_research_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM cm_research_sessions WHERE id = ?", (session_id,)
            ).fetchone()
        return dict(row) if row else None

    def get_research_session_by_marker(self, marker_file_path: str) -> Optional[Dict[str, Any]]:
        if not marker_file_path:
            return None
        with self._connect() as conn:
            row = conn.execute(
                """SELECT * FROM cm_research_sessions
                   WHERE marker_file_path = ?
                   ORDER BY created_at DESC
                   LIMIT 1""",
                (marker_file_path,),
            ).fetchone()
        return dict(row) if row else None

    def list_research_sessions(self, limit: int = 20) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM cm_research_sessions ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def update_research_session(self, session_id: str, **kwargs):
        allowed = {
            "marker_file_path", "video_file_path",
            "candidate_count", "kept_count", "skipped_count",
            "status", "error_message", "completed_at",
        }
        fields, values = [], []
        for k, v in kwargs.items():
            if k in allowed:
                fields.append(f"{k} = ?")
                values.append(v)
        if not fields:
            return
        values.append(session_id)
        with self._connect() as conn:
            conn.execute(
                f"UPDATE cm_research_sessions SET {', '.join(fields)} WHERE id = ?",
                values,
            )

    def delete_research_candidate(self, candidate_id: str):
        """Permanently delete a research candidate."""
        with self._connect() as conn:
            conn.execute(
                "DELETE FROM cm_research_candidates WHERE id = ?",
                (candidate_id,)
            )

    # -------------------------------------------------------------------

    # ------------------------------------------------------------------
    # Reactor Watchlist
    # ------------------------------------------------------------------

    # Tier-1 reactors — seeded on first DB init
    TIER1_REACTORS = [
        # Pillar 1: Generalists & Absurdity
        ("@penguinz0",        "MoistCr1TiKaL",         "generalist"),
        ("@JoeBartolozzi",    "Joe Bartolozzi",         "generalist"),
        ("@oompaville",       "Oompaville",             "generalist"),
        ("@ChadChadd",        "Chad Chad",              "generalist"),
        ("@2Danny2Furious",   "Danny Gonzalez (2nd)",   "generalist"),
        # Pillar 2: Deep Dives, Drama & Documentaries
        ("@AsmonTV",          "Asmongold",              "drama"),
        ("@ludwigreacts3086", "Ludwig Reacts",          "drama"),
        ("@iNabber",          "iNabber",                "drama"),
        ("@xQcReacts",        "xQc Reacts",             "drama"),
        # Pillar 3: Tech, Finance & Scams
        ("@SomeOrdinaryGamers", "SomeOrdinaryGamers",   "tech"),
        ("@CruelWorldHappyMind", "Cruel World Happy Mind", "tech"),
        # Pillar 4: Culture & Social Friction
        ("@AbaNPreach",       "Aba N Preach",           "culture"),
        ("@agent00everything", "Agent 00",              "culture"),
    ]

    def _seed_tier1_reactors(self):
        """Seed Tier-1 reactors if the watchlist is empty."""
        with self._connect() as conn:
            count = conn.execute("SELECT COUNT(*) FROM cm_reactor_watchlist").fetchone()[0]
            if count > 0:
                return  # Already seeded
            now = datetime.now(timezone.utc).isoformat()
            for handle, name, pillar in self.TIER1_REACTORS:
                conn.execute(
                    """INSERT OR IGNORE INTO cm_reactor_watchlist
                       (id, handle, name, pillar, status, created_at)
                       VALUES (?, ?, ?, ?, 'active', ?)""",
                    (str(uuid.uuid4()), handle, name, pillar, now),
                )
            log.info("Seeded %d Tier-1 reactors", len(self.TIER1_REACTORS))

    def list_reactors(self, status: str = None) -> List[Dict]:
        """List all reactors, optionally filtered by status."""
        with self._connect() as conn:
            if status:
                rows = conn.execute(
                    "SELECT * FROM cm_reactor_watchlist WHERE status = ? ORDER BY pillar, name",
                    (status,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM cm_reactor_watchlist ORDER BY pillar, name"
                ).fetchall()
        return [dict(r) for r in rows]

    def add_reactor(self, handle: str, name: str, pillar: str) -> str:
        """Add a reactor to the watchlist. Returns ID."""
        rid = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO cm_reactor_watchlist
                   (id, handle, name, pillar, status, created_at)
                   VALUES (?, ?, ?, ?, 'active', ?)""",
                (rid, handle, name, pillar, now),
            )
        return rid

    def update_reactor(self, reactor_id: str, **kwargs):
        """Update reactor fields (name, handle, pillar, status, last_scanned_at)."""
        allowed = {"name", "handle", "pillar", "status", "last_scanned_at"}
        fields, values = [], []
        for k, v in kwargs.items():
            if k in allowed:
                fields.append(f"{k} = ?")
                values.append(v)
        if not fields:
            return
        values.append(reactor_id)
        with self._connect() as conn:
            conn.execute(
                f"UPDATE cm_reactor_watchlist SET {', '.join(fields)} WHERE id = ?",
                values,
            )

    def delete_reactor(self, reactor_id: str):
        """Remove a reactor from the watchlist."""
        with self._connect() as conn:
            conn.execute("DELETE FROM cm_reactor_watchlist WHERE id = ?", (reactor_id,))

    # ------------------------------------------------------------------
    # VIP Source Channels
    # ------------------------------------------------------------------

    def list_vip_channels(self, limit: int = 500) -> List[Dict]:
        """List all VIP source channels, ordered by hit count descending."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM cm_vip_source_channels ORDER BY hit_count DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def add_vip_channel(
        self,
        channel_id: str,
        channel_name: str,
        channel_url: str = "",
        discovered_via: str = "manual",
    ) -> Optional[str]:
        """Add a VIP source channel. Returns ID or None if duplicate."""
        now = datetime.now(timezone.utc).isoformat()
        vid = str(uuid.uuid4())
        with self._connect() as conn:
            try:
                conn.execute(
                    """INSERT INTO cm_vip_source_channels
                       (id, channel_id, channel_name, channel_url, discovered_via, hit_count, last_hit_at, created_at)
                       VALUES (?, ?, ?, ?, ?, 1, ?, ?)""",
                    (vid, channel_id, channel_name, channel_url, discovered_via, now, now),
                )
                return vid
            except sqlite3.IntegrityError:
                # Already exists — bump hit_count
                conn.execute(
                    """UPDATE cm_vip_source_channels
                       SET hit_count = hit_count + 1, last_hit_at = ?
                       WHERE channel_id = ?""",
                    (now, channel_id),
                )
                return None

    def update_vip_channel(self, vip_id: str, **kwargs):
        """Update VIP channel fields."""
        allowed = {"channel_name", "channel_url", "discovered_via", "hit_count", "last_hit_at"}
        fields, values = [], []
        for k, v in kwargs.items():
            if k in allowed:
                fields.append(f"{k} = ?")
                values.append(v)
        if not fields:
            return
        values.append(vip_id)
        with self._connect() as conn:
            conn.execute(
                f"UPDATE cm_vip_source_channels SET {', '.join(fields)} WHERE id = ?",
                values,
            )

    def delete_vip_channel(self, vip_id: str):
        """Remove a VIP source channel."""
        with self._connect() as conn:
            conn.execute("DELETE FROM cm_vip_source_channels WHERE id = ?", (vip_id,))

    def get_vip_channel_by_id(self, channel_id: str) -> Optional[Dict]:
        """Look up a VIP channel by YouTube channel ID."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM cm_vip_source_channels WHERE channel_id = ?",
                (channel_id,),
            ).fetchone()
        return dict(row) if row else None

    # ------------------------------------------------------------------
    # Research Feedback Loop (Phase B)
    # ------------------------------------------------------------------

    def link_research_to_content(
        self,
        candidate_id: str,
        content_id: str,
        video_id: Optional[str] = None,
        video_title: Optional[str] = None,
        channel_name: Optional[str] = None,
    ):
        """Link a research candidate to created content/video."""
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            # Update candidate with content link
            conn.execute(
                """UPDATE cm_research_candidates
                   SET content_id = ?, status = 'created'
                   WHERE id = ?""",
                (content_id, candidate_id),
            )
            # Add feedback record
            conn.execute(
                """INSERT INTO cm_research_feedback
                   (id, candidate_id, content_id, feedback_type, notes, created_at)
                   VALUES (?, ?, ?, 'reacted', ?, ?)""",
                (str(uuid.uuid4())[:8], candidate_id, content_id,
                 f"video_id={video_id}" if video_id else "", now),
            )
            # Update content with video metadata if provided
            if video_id:
                conn.execute(
                    """UPDATE cm_content
                       SET youtube_video_id = ?
                       WHERE id = ?""",
                    (video_id, content_id),
                )
        log.info("Linked candidate %s to content %s (video_id=%s)", candidate_id, content_id, video_id)

    def record_video_performance(
        self,
        video_id: str,
        views: int,
        likes: int = None,
        comments: int = None,
        created_at: str = None,
    ):
        """Record performance metrics for a YouTube video."""
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            # Find content by video_id
            row = conn.execute(
                "SELECT id FROM cm_content WHERE youtube_video_id = ?",
                (video_id,),
            ).fetchone()
            content_id = row["id"] if row else None

            # Check for existing analytics record
            existing = conn.execute(
                "SELECT id FROM cm_analytics WHERE youtube_video_id = ?",
                (video_id,),
            ).fetchone()

            if existing:
                # Update existing record
                conn.execute(
                    """UPDATE cm_analytics SET
                       views = ?, likes = ?, comments = ?, scraped_at = ?
                       WHERE youtube_video_id = ?""",
                    (views, likes, comments, now, video_id),
                )
            else:
                # Insert new record
                conn.execute(
                    """INSERT INTO cm_analytics
                       (id, content_id, youtube_video_id, views, likes, comments, scraped_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (str(uuid.uuid4())[:8], content_id, video_id, views, likes, comments, now),
                )

            # Backfill feedback if we have a content link
            if content_id:
                conn.execute(
                    """UPDATE cm_research_feedback SET performance_views = ?
                       WHERE content_id = ? AND feedback_type = 'reacted'""",
                    (views, content_id),
                )
        log.info("Recorded performance for video %s: %d views", video_id, views)

    def get_source_performance(
        self,
        run_id: str = None,
        days_back: int = 30,
    ) -> List[Dict[str, Any]]:
        """Calculate hit rate and performance per source channel."""
        sql = """
            SELECT
                c.source_channel as source_name,
                COUNT(*) as total_candidates,
                SUM(CASE WHEN c.status IN ('promoted', 'briefed', 'approved', 'created') THEN 1 ELSE 0 END) as promoted,
                SUM(CASE WHEN c.status IN ('promoted', 'briefed', 'approved', 'created') THEN 1 ELSE 0 END) * 1.0 / COUNT(*) as hit_rate,
                AVG(f.performance_views) as avg_views
            FROM cm_research_candidates c
            LEFT JOIN cm_research_feedback f ON c.id = f.candidate_id
            WHERE c.source_channel IS NOT NULL AND c.source_channel != ''
        """
        params: List[Any] = []

        if run_id:
            sql += " AND c.run_id = ?"
            params.append(run_id)
        else:
            # Filter by days_back using date() to handle ISO format
            sql += f" AND date(c.created_at) >= date('now', '-{days_back} days')"

        sql += " GROUP BY c.source_channel HAVING COUNT(*) >= 3 ORDER BY hit_rate DESC"

        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def get_top_sources(
        self,
        min_candidates: int = 10,
        min_hit_rate: float = 0.1,
    ) -> List[Dict[str, Any]]:
        """Get top-performing sources for VIP discovery."""
        sql = """
            SELECT
                c.source_channel as source_name,
                c.source_channel_url as channel_url,
                COUNT(*) as total_candidates,
                SUM(CASE WHEN c.status IN ('promoted', 'briefed', 'approved', 'created') THEN 1 ELSE 0 END) as promoted,
                SUM(CASE WHEN c.status IN ('promoted', 'briefed', 'approved', 'created') THEN 1 ELSE 0 END) * 1.0 / COUNT(*) as hit_rate
            FROM cm_research_candidates c
            WHERE c.source_channel IS NOT NULL AND c.source_channel != ''
            GROUP BY c.source_channel
            HAVING COUNT(*) >= ? AND hit_rate >= ?
            ORDER BY hit_rate DESC, promoted DESC
            LIMIT 20
        """
        with self._connect() as conn:
            rows = conn.execute(sql, (min_candidates, min_hit_rate)).fetchall()
        return [dict(r) for r in rows]

    def get_underperforming_sources(
        self,
        max_hit_rate: float = 0.05,
        min_candidates: int = 10,
    ) -> List[Dict[str, Any]]:
        """Get sources that are underperforming (poor hit rate)."""
        sql = """
            SELECT
                c.source_channel as source_name,
                COUNT(*) as total_candidates,
                SUM(CASE WHEN c.status IN ('promoted', 'briefed', 'approved', 'created') THEN 1 ELSE 0 END) as promoted,
                SUM(CASE WHEN c.status IN ('promoted', 'briefed', 'approved', 'created') THEN 1 ELSE 0 END) * 1.0 / COUNT(*) as hit_rate
            FROM cm_research_candidates c
            WHERE c.source_channel IS NOT NULL AND c.source_channel != ''
            GROUP BY c.source_channel
            HAVING COUNT(*) >= ? AND hit_rate <= ?
            ORDER BY hit_rate ASC
            LIMIT 20
        """
        with self._connect() as conn:
            rows = conn.execute(sql, (min_candidates, max_hit_rate)).fetchall()
        return [dict(r) for r in rows]

    def adjust_source_scores(
        self,
        source_name: str,
        multiplier: float = 1.0,
    ) -> int:
        """Adjust goldilocks_score for candidates from a specific source."""
        with self._connect() as conn:
            result = conn.execute(
                """UPDATE cm_research_candidates
                   SET goldilocks_score = goldilocks_score * ?
                   WHERE source_channel = ? AND status = 'discovered'""",
                (multiplier, source_name),
            )
            return result.rowcount

