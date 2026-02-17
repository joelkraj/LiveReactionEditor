"""
System Controller - Bob's control panel for LRE-v3

This module gives Bob full control over the LRE-v3 system.
"""

import sqlite3
import logging
from datetime import datetime
from typing import Dict, Any, Optional

log = logging.getLogger(__name__)

# System flag defaults
DEFAULT_FLAGS = {
    "feature_research": True,
    "feature_uploads": True,
    "feature_shorts_factory": True,
    "feature_scheduler": True,
    "feature_nightly_research": True,
    "vibe_threshold": 6,
    "daily_longform_target": 10,
    "daily_shorts_target": 100,
    "auto_approve_vip": True,
    "max_accounts": 20,
    "transcript_ttl_days": 30,  # Keep transcripts for 30 days
}


class SystemController:
    """Bob's control panel for LRE-v3."""
    
    def __init__(self, db_path: str):
        self.db_path = db_path
        self._ensure_system_table()
    
    def _ensure_system_table(self):
        """Ensure system tables exist."""
        conn = sqlite3.connect(self.db_path)
        cur = conn.cursor()
        
        # System flags table
        cur.execute("""
            CREATE TABLE IF NOT EXISTS cm_system_flags (
                key TEXT PRIMARY KEY,
                value TEXT,
                updated_at TEXT
            )
        """)
        
        # System logs
        cur.execute("""
            CREATE TABLE IF NOT EXISTS cm_system_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                action TEXT,
                details TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Initialize default flags
        for key, value in DEFAULT_FLAGS.items():
            cur.execute("""
                INSERT OR IGNORE INTO cm_system_flags (key, value, updated_at)
                VALUES (?, ?, ?)
            """, (key, str(value), datetime.now().isoformat()))
        
        conn.commit()
        conn.close()
    
    def get_flag(self, key: str) -> Any:
        """Get a system flag."""
        conn = sqlite3.connect(self.db_path)
        cur = conn.cursor()
        cur.execute("SELECT value FROM cm_system_flags WHERE key = ?", (key,))
        row = cur.fetchone()
        conn.close()
        
        if row is None:
            return DEFAULT_FLAGS.get(key)
        
        # Parse value
        if row[0] == "True":
            return True
        elif row[0] == "False":
            return False
        elif row[0].isdigit():
            return int(row[0])
        return row[0]
    
    def set_flag(self, key: str, value: Any) -> bool:
        """Set a system flag."""
        conn = sqlite3.connect(self.db_path)
        cur = conn.cursor()
        
        # Log the change
        cur.execute("""
            INSERT INTO cm_system_logs (action, details)
            VALUES (?, ?)
        """, (f"set_flag:{key}", f"{value}"))
        
        cur.execute("""
            INSERT OR REPLACE INTO cm_system_flags (key, value, updated_at)
            VALUES (?, ?, ?)
        """, (key, str(value), datetime.now().isoformat()))
        
        conn.commit()
        conn.close()
        log.info(f"System flag set: {key} = {value}")
        return True
    
    def get_all_flags(self) -> Dict[str, Any]:
        """Get all system flags."""
        conn = sqlite3.connect(self.db_path)
        cur = conn.cursor()
        cur.execute("SELECT key, value FROM cm_system_flags")
        rows = cur.fetchall()
        conn.close()
        
        flags = {}
        for key, value in rows:
            if value == "True":
                flags[key] = True
            elif value == "False":
                flags[key] = False
            elif value.isdigit():
                flags[key] = int(value)
            else:
                flags[key] = value
        return flags
    
    def log_action(self, action: str, details: str = ""):
        """Log a system action."""
        conn = sqlite3.connect(self.db_path)
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO cm_system_logs (action, details)
            VALUES (?, ?)
        """, (action, details))
        conn.commit()
        conn.close()
    
    def get_recent_logs(self, limit: int = 50) -> list:
        """Get recent system logs."""
        conn = sqlite3.connect(self.db_path)
        cur = conn.cursor()
        cur.execute("""
            SELECT action, details, created_at 
            FROM cm_system_logs 
            ORDER BY created_at DESC 
            LIMIT ?
        """, (limit,))
        rows = cur.fetchall()
        conn.close()
        return rows
    
    def cleanup_old_transcripts(self) -> int:
        """Delete transcripts older than TTL (default 30 days)."""
        import time
        
        ttl_days = self.get_flag("transcript_ttl_days")
        if ttl_days <= 0:
            return 0  # Disabled
        
        conn = sqlite3.connect(self.db_path)
        cur = conn.cursor()
        
        # Delete old transcripts
        cur.execute("""
            UPDATE cm_research_candidates 
            SET transcript = NULL, transcript_fetched_at = NULL
            WHERE transcript IS NOT NULL 
            AND transcript_fetched_at IS NOT NULL
            AND datetime(transcript_fetched_at) < datetime('now', '-' || ? || ' days')
        """, (ttl_days,))
        
        deleted = cur.rowcount
        conn.commit()
        conn.close()
        
        if deleted > 0:
            log.info(f"Cleaned up {deleted} old transcripts (TTL: {ttl_days} days)")
        return deleted


# Convenience functions
def get_controller(db_path: str = None) -> SystemController:
    """Get system controller instance."""
    if db_path is None:
        db_path = r"C:\Users\Yeyian PC\Videos\ContentBot\lre.db"
    return SystemController(db_path)
