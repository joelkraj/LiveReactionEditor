"""
SQLite job queue for batch automation.

Stores batch processing jobs with status tracking, progress, and error handling.
Database lives at {workspace}/lre.db.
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
CREATE TABLE IF NOT EXISTS batch_jobs (
    id TEXT PRIMARY KEY,
    input_file TEXT NOT NULL,
    output_file TEXT,
    status TEXT NOT NULL DEFAULT 'pending',
    created_at TEXT NOT NULL,
    started_at TEXT,
    completed_at TEXT,
    progress_percent REAL DEFAULT 0,
    progress_stage TEXT DEFAULT '',
    error_message TEXT,
    config_json TEXT
);
"""


class BatchDatabase:
    """SQLite-backed job queue for batch video processing."""

    def __init__(self, db_path: str):
        self.db_path = db_path
        self._ensure_schema()

    def _ensure_schema(self):
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(_SCHEMA)
        log.info("Batch database ready at %s", self.db_path)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def create_job(self, input_file: str, config: Optional[Dict[str, Any]] = None) -> str:
        """Create a new pending job. Returns the job ID."""
        job_id = str(uuid.uuid4())[:8]
        now = datetime.now(timezone.utc).isoformat()
        config_json = json.dumps(config) if config else None

        with self._connect() as conn:
            conn.execute(
                """INSERT INTO batch_jobs (id, input_file, status, created_at, config_json)
                   VALUES (?, ?, 'pending', ?, ?)""",
                (job_id, input_file, now, config_json),
            )
        log.info("Created batch job %s for %s", job_id, input_file)
        return job_id

    def update_status(
        self,
        job_id: str,
        status: str,
        output_file: Optional[str] = None,
        error_message: Optional[str] = None,
    ):
        """Update job status and optional fields."""
        now = datetime.now(timezone.utc).isoformat()
        fields = ["status = ?"]
        values: list = [status]

        if status == "processing":
            fields.append("started_at = ?")
            values.append(now)
        elif status in ("completed", "failed"):
            fields.append("completed_at = ?")
            values.append(now)

        if output_file is not None:
            fields.append("output_file = ?")
            values.append(output_file)

        if error_message is not None:
            fields.append("error_message = ?")
            values.append(error_message)

        values.append(job_id)
        sql = f"UPDATE batch_jobs SET {', '.join(fields)} WHERE id = ?"

        with self._connect() as conn:
            conn.execute(sql, values)

    def update_progress(self, job_id: str, percent: float, stage: str = ""):
        """Update progress for an active job."""
        with self._connect() as conn:
            conn.execute(
                "UPDATE batch_jobs SET progress_percent = ?, progress_stage = ? WHERE id = ?",
                (percent, stage, job_id),
            )

    def get_job(self, job_id: str) -> Optional[Dict[str, Any]]:
        """Get a single job by ID."""
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM batch_jobs WHERE id = ?", (job_id,)).fetchone()
        return dict(row) if row else None

    def get_all_jobs(self) -> List[Dict[str, Any]]:
        """Get all jobs ordered by creation time (newest first)."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM batch_jobs ORDER BY created_at DESC"
            ).fetchall()
        return [dict(r) for r in rows]

    def get_pending_jobs(self) -> List[Dict[str, Any]]:
        """Get pending jobs in FIFO order."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM batch_jobs WHERE status = 'pending' ORDER BY created_at ASC"
            ).fetchall()
        return [dict(r) for r in rows]

    def delete_job(self, job_id: str):
        """Delete a job by ID."""
        with self._connect() as conn:
            conn.execute("DELETE FROM batch_jobs WHERE id = ?", (job_id,))
        log.info("Deleted batch job %s", job_id)

    def reset_stale_processing(self):
        """Reset any jobs stuck in 'processing' state (e.g. after crash)."""
        with self._connect() as conn:
            conn.execute(
                "UPDATE batch_jobs SET status = 'pending', started_at = NULL, "
                "progress_percent = 0, progress_stage = '' "
                "WHERE status = 'processing'"
            )
            count = conn.execute("SELECT changes()").fetchone()[0]
        if count:
            log.warning("Reset %d stale processing jobs to pending", count)
