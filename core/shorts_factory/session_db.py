"""
SQLite database for Shorts Factory sessions and clips.

Stores session metadata, detected clips, and export state.
Database lives at {workspace}/lre.db (shared with batch automation).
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
CREATE TABLE IF NOT EXISTS sf_sessions (
    id TEXT PRIMARY KEY,
    file_path TEXT NOT NULL,
    marker_path TEXT,
    duration REAL DEFAULT 0,
    clip_count INTEGER DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'pending',
    created_at TEXT NOT NULL,
    analyzed_at TEXT,
    error_message TEXT
);

CREATE TABLE IF NOT EXISTS sf_clips (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    clip_start REAL NOT NULL,
    clip_end REAL NOT NULL,
    duration REAL NOT NULL,
    score REAL DEFAULT 0,
    marker_type TEXT DEFAULT 'auto',
    platform TEXT DEFAULT '',
    voice_energy REAL DEFAULT 0,
    desktop_energy REAL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'detected',
    export_path TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (session_id) REFERENCES sf_sessions(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS sf_batch_jobs (
    id TEXT PRIMARY KEY,
    input_file TEXT NOT NULL,
    marker_path TEXT,
    session_id TEXT,
    status TEXT NOT NULL DEFAULT 'pending',
    created_at TEXT NOT NULL,
    started_at TEXT,
    completed_at TEXT,
    progress_percent REAL DEFAULT 0,
    progress_stage TEXT DEFAULT '',
    error_message TEXT,
    clips_exported INTEGER DEFAULT 0,
    total_clips INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS sf_processed_files (
    file_path TEXT PRIMARY KEY,
    file_hash TEXT,
    processed_at TEXT NOT NULL
);
"""


class SFDatabase:
    """SQLite-backed storage for Shorts Factory sessions and clips."""

    def __init__(self, db_path: str):
        self.db_path = db_path
        self._ensure_schema()

    def _ensure_schema(self):
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(_SCHEMA)
            # Migration: add platform column if missing (existing DBs)
            try:
                conn.execute("SELECT platform FROM sf_clips LIMIT 1")
            except Exception:
                try:
                    conn.execute("ALTER TABLE sf_clips ADD COLUMN platform TEXT DEFAULT ''")
                except Exception:
                    pass
        log.info("Shorts Factory database ready at %s", self.db_path)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    # -----------------------------------------------------------------------
    # Sessions
    # -----------------------------------------------------------------------

    def create_session(self, file_path: str, marker_path: Optional[str] = None) -> str:
        """Create a new session. Returns the session ID."""
        session_id = str(uuid.uuid4())[:8]
        now = datetime.now(timezone.utc).isoformat()

        with self._connect() as conn:
            conn.execute(
                """INSERT INTO sf_sessions (id, file_path, marker_path, status, created_at)
                   VALUES (?, ?, ?, 'pending', ?)""",
                (session_id, file_path, marker_path, now),
            )
        log.info("Created SF session %s for %s", session_id, file_path)
        return session_id

    def update_session(self, session_id: str, **kwargs):
        """Update session fields."""
        allowed = {"status", "duration", "clip_count", "error_message", "analyzed_at", "marker_path", "file_path"}
        fields = []
        values = []
        for k, v in kwargs.items():
            if k in allowed:
                fields.append(f"{k} = ?")
                values.append(v)
        if not fields:
            return
        values.append(session_id)
        sql = f"UPDATE sf_sessions SET {', '.join(fields)} WHERE id = ?"
        with self._connect() as conn:
            conn.execute(sql, values)

    def get_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM sf_sessions WHERE id = ?", (session_id,)).fetchone()
        return dict(row) if row else None

    def get_all_sessions(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM sf_sessions ORDER BY created_at DESC"
            ).fetchall()
        return [dict(r) for r in rows]

    def delete_session(self, session_id: str):
        """Delete a session and its clips (CASCADE)."""
        with self._connect() as conn:
            conn.execute("DELETE FROM sf_sessions WHERE id = ?", (session_id,))
        log.info("Deleted SF session %s", session_id)

    # -----------------------------------------------------------------------
    # Clips
    # -----------------------------------------------------------------------

    def add_clips(self, session_id: str, clips: List[Dict[str, Any]]):
        """Bulk insert detected clips for a session."""
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            for clip in clips:
                clip_id = str(uuid.uuid4())[:8]
                conn.execute(
                    """INSERT INTO sf_clips
                       (id, session_id, clip_start, clip_end, duration, score,
                        marker_type, platform, voice_energy, desktop_energy,
                        status, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'detected', ?)""",
                    (
                        clip_id,
                        session_id,
                        clip["clip_start"],
                        clip["clip_end"],
                        clip["duration"],
                        clip.get("score", 0),
                        clip.get("marker_type", "auto"),
                        clip.get("platform", ""),
                        clip.get("voice_energy", 0),
                        clip.get("desktop_energy", 0),
                        now,
                    ),
                )
            # Update session clip count
            conn.execute(
                "UPDATE sf_sessions SET clip_count = ? WHERE id = ?",
                (len(clips), session_id),
            )
        log.info("Added %d clips to session %s", len(clips), session_id)

    def get_clips(self, session_id: str) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM sf_clips WHERE session_id = ? ORDER BY clip_start ASC",
                (session_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def update_clip(self, clip_id: str, **kwargs):
        """Update clip fields."""
        import json
        allowed = {"status", "export_path", "score", "desktop_crop"}
        fields = []
        values = []
        for k, v in kwargs.items():
            if k in allowed:
                # Serialize dicts to JSON
                if isinstance(v, dict):
                    v = json.dumps(v)
                fields.append(f"{k} = ?")
                values.append(v)
        if not fields:
            return
        values.append(clip_id)
        sql = f"UPDATE sf_clips SET {', '.join(fields)} WHERE id = ?"
        with self._connect() as conn:
            conn.execute(sql, values)

    def get_clips_by_ids(self, clip_ids: List[str]) -> List[Dict[str, Any]]:
        if not clip_ids:
            return []
        placeholders = ",".join("?" * len(clip_ids))
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM sf_clips WHERE id IN ({placeholders}) ORDER BY clip_start ASC",
                clip_ids,
            ).fetchall()
        return [dict(r) for r in rows]

    def delete_clips(self, clip_ids: List[str]):
        if not clip_ids:
            return
        placeholders = ",".join("?" * len(clip_ids))
        with self._connect() as conn:
            conn.execute(f"DELETE FROM sf_clips WHERE id IN ({placeholders})", clip_ids)

    # -----------------------------------------------------------------------
    # Batch Jobs
    # -----------------------------------------------------------------------

    def create_batch_job(self, input_file: str, marker_path: Optional[str] = None) -> str:
        """Create a new pending batch job. Returns the job ID."""
        job_id = str(uuid.uuid4())[:8]
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO sf_batch_jobs
                   (id, input_file, marker_path, status, created_at)
                   VALUES (?, ?, ?, 'pending', ?)""",
                (job_id, input_file, marker_path, now),
            )
        log.info("Created SF batch job %s for %s", job_id, input_file)
        return job_id

    def get_pending_jobs(self) -> List[Dict[str, Any]]:
        """Get all pending batch jobs, oldest first."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM sf_batch_jobs WHERE status = 'pending' ORDER BY created_at ASC"
            ).fetchall()
        return [dict(r) for r in rows]

    def get_all_batch_jobs(self) -> List[Dict[str, Any]]:
        """Get all batch jobs."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM sf_batch_jobs ORDER BY created_at DESC"
            ).fetchall()
        return [dict(r) for r in rows]

    def update_status(self, job_id: str, status: str, **kwargs):
        """Update batch job status and optional fields."""
        fields = ["status = ?"]
        values = [status]

        if status == "processing":
            fields.append("started_at = ?")
            values.append(datetime.now(timezone.utc).isoformat())
        elif status in ("completed", "failed"):
            fields.append("completed_at = ?")
            values.append(datetime.now(timezone.utc).isoformat())

        for k in ("error_message", "session_id", "clips_exported", "total_clips"):
            if k in kwargs:
                fields.append(f"{k} = ?")
                values.append(kwargs[k])

        values.append(job_id)
        sql = f"UPDATE sf_batch_jobs SET {', '.join(fields)} WHERE id = ?"
        with self._connect() as conn:
            conn.execute(sql, values)

    def update_progress(self, job_id: str, percent: float, stage: str):
        """Update batch job progress."""
        with self._connect() as conn:
            conn.execute(
                "UPDATE sf_batch_jobs SET progress_percent = ?, progress_stage = ? WHERE id = ?",
                (percent, stage, job_id),
            )

    def delete_batch_job(self, job_id: str):
        """Delete a batch job."""
        with self._connect() as conn:
            conn.execute("DELETE FROM sf_batch_jobs WHERE id = ?", (job_id,))
        log.info("Deleted SF batch job %s", job_id)

    def reset_stale_processing(self):
        """Reset any jobs stuck in 'processing' to 'pending' (e.g. after crash)."""
        with self._connect() as conn:
            conn.execute(
                "UPDATE sf_batch_jobs SET status = 'pending', progress_percent = 0 "
                "WHERE status = 'processing'"
            )

    def is_file_processed(self, file_path: str) -> bool:
        """Check if a file has already been processed."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM sf_processed_files WHERE file_path = ?", (file_path,)
            ).fetchone()
        return row is not None

    def mark_file_processed(self, file_path: str, file_hash: str = ""):
        """Mark a file as processed to avoid duplicates."""
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO sf_processed_files (file_path, file_hash, processed_at) "
                "VALUES (?, ?, ?)",
                (file_path, file_hash, now),
            )
