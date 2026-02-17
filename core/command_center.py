"""
Bob's Command Center - All system access in one place

This module gives Bob complete access to the LRE-v3 system.
"""

import os
import sys
import logging
import subprocess
from pathlib import Path
from datetime import datetime

# Setup path
WORKSPACE = r"C:\Users\Yeyian PC\Desktop\LiveReactionEditor\LiveReactionEditor-v3"
DB_PATH = r"C:\Users\Yeyian PC\Videos\ContentBot\lre.db"

# Add workspace to path
sys.path.insert(0, WORKSPACE)

logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)


class CommandCenter:
    """Bob's command center for LRE-v3."""
    
    def __init__(self):
        self.workspace = WORKSPACE
        self.db_path = DB_PATH
        self.system_controller = None
        
    # ==================== SYSTEM ====================
    
    def status(self) -> dict:
        """Get full system status."""
        import sqlite3
        conn = sqlite3.connect(self.db_path)
        cur = conn.cursor()
        
        status = {}
        
        # Candidates
        status['briefed'] = cur.execute(
            "SELECT COUNT(*) FROM cm_research_candidates WHERE status=?", ('briefed',)
        ).fetchone()[0]
        status['approved'] = cur.execute(
            "SELECT COUNT(*) FROM cm_research_candidates WHERE status=?", ('approved',)
        ).fetchone()[0]
        
        # Accounts
        status['accounts'] = cur.execute(
            "SELECT COUNT(*) FROM cm_accounts"
        ).fetchone()[0]
        
        # VIPs
        status['vips'] = cur.execute(
            "SELECT COUNT(*) FROM cm_vip_source_channels"
        ).fetchone()[0]
        
        # Upload jobs
        status['pending_uploads'] = cur.execute(
            "SELECT COUNT(*) FROM cm_upload_jobs WHERE status=?", ('pending',)
        ).fetchone()[0]
        
        conn.close()
        return status
    
    def get_flags(self) -> dict:
        """Get system flags."""
        from core.system_controller import get_controller
        return get_controller(self.db_path).get_all_flags()
    
    def set_flag(self, key: str, value) -> bool:
        """Set a system flag."""
        from core.system_controller import get_controller
        return get_controller(self.db_path).set_flag(key, value)
    
    # ==================== RESEARCH ====================
    
    def run_research(self, pillar: str = None) -> dict:
        """Run research for a pillar or all pillars."""
        import asyncio
        from core.content_manager.research_agent import ResearchAgent
        from core.content_manager.db import CMDatabase
        
        db = CMDatabase(self.db_path)
        agent = ResearchAgent(db, workspace_path=self.workspace)
        
        # Run all pillars
        pillars = ['drama', 'finance', 'politics', 'tech', 'documentary', 'viral', 'gaming', 'commentary']
        
        results = {}
        for p in pillars:
            log.info(f"Running research for {p}...")
            result = asyncio.run(agent.run_longform(pillar=p, quota=20))
            results[p] = result
        
        return results
    
    def run_vip_poll(self) -> dict:
        """Poll VIP channels for new content."""
        import asyncio
        from core.content_manager.research_agent import ResearchAgent
        from core.content_manager.db import CMDatabase
        
        db = CMDatabase(self.db_path)
        agent = ResearchAgent(db, workspace_path=self.workspace)
        
        result = asyncio.run(agent.poll_vip_channels())
        return result
    
    # ==================== DATABASE ====================
    
    def query(self, sql: str, params: tuple = ()) -> list:
        """Run a raw SQL query."""
        import sqlite3
        conn = sqlite3.connect(self.db_path)
        cur = conn.cursor()
        cur.execute(sql, params)
        rows = cur.fetchall()
        conn.close()
        return rows
    
    def get_candidate_transcript(self, candidate_id: str) -> str:
        """Get transcript for a candidate."""
        import sqlite3
        conn = sqlite3.connect(self.db_path)
        cur = conn.cursor()
        cur.execute("SELECT transcript, transcript_fetched_at FROM cm_research_candidates WHERE id = ?", (candidate_id,))
        row = cur.fetchone()
        conn.close()
        if row and row[0]:
            return row[0]
        return None
    
    def cleanup_transcripts(self) -> int:
        """Clean up old transcripts based on TTL."""
        from core.system_controller import get_controller
        return get_controller(self.db_path).cleanup_old_transcripts()
    
    def get_candidates(self, status: str = None, limit: int = 10) -> list:
        """Get candidates."""
        import sqlite3
        conn = sqlite3.connect(self.db_path)
        cur = conn.cursor()
        
        if status:
            cur.execute("""
                SELECT id, source_title, source_channel, category, status, outlier_multiplier
                FROM cm_research_candidates 
                WHERE status = ?
                ORDER BY outlier_multiplier DESC
                LIMIT ?
            """, (status, limit))
        else:
            cur.execute("""
                SELECT id, source_title, source_channel, category, status, outlier_multiplier
                FROM cm_research_candidates 
                ORDER BY outlier_multiplier DESC
                LIMIT ?
            """, (limit,))
        
        rows = cur.fetchall()
        conn.close()
        return rows
    
    # ==================== ACCOUNTS ====================
    
    def get_accounts(self) -> list:
        """Get all accounts."""
        import sqlite3
        conn = sqlite3.connect(self.db_path)
        cur = conn.cursor()
        cur.execute("SELECT id, name, platform, status FROM cm_accounts")
        rows = cur.fetchall()
        conn.close()
        return rows
    
    def add_account(self, name: str, platform: str = 'youtube') -> str:
        """Add a new account."""
        import uuid
        import sqlite3
        
        account_id = str(uuid.uuid4())[:8]
        
        conn = sqlite3.connect(self.db_path)
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO cm_accounts (id, name, platform, status, created_at)
            VALUES (?, ?, ?, 'pending', ?)
        """, (account_id, name, platform, datetime.now().isoformat()))
        conn.commit()
        conn.close()
        
        log.info(f"Added account: {name} ({account_id})")
        return account_id
    
    # ==================== VIPs ====================
    
    def get_vips(self) -> list:
        """Get all VIP channels."""
        import sqlite3
        conn = sqlite3.connect(self.db_path)
        cur = conn.cursor()
        cur.execute("""
            SELECT channel_name, channel_id, hit_count, discovered_via
            FROM cm_vip_source_channels
            ORDER BY hit_count DESC
        """)
        rows = cur.fetchall()
        conn.close()
        return rows
    
    def add_vip(self, channel_name: str, channel_id: str, channel_url: str = "") -> bool:
        """Add a VIP channel."""
        import uuid
        import sqlite3
        
        conn = sqlite3.connect(self.db_path)
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO cm_vip_source_channels 
            (id, channel_id, channel_name, channel_url, discovered_via, hit_count, created_at)
            VALUES (?, ?, ?, ?, 'manual', 0, ?)
        """, (str(uuid.uuid4()), channel_id, channel_name, channel_url, datetime.now().isoformat()))
        conn.commit()
        conn.close()
        
        log.info(f"Added VIP: {channel_name}")
        return True
    
    # ==================== SCHEDULER ====================
    
    def schedule_content(self, content_id: str, account_id: str = None) -> dict:
        """Schedule content for upload."""
        from core.content_manager.scheduler import schedule_content
        from core.content_manager.db import CMDatabase
        
        db = CMDatabase(self.db_path)
        result = schedule_content(db, content_id, account_id)
        return result
    
    # ==================== UPLOADS ====================
    
    def queue_upload(self, content_id: str, account_id: str) -> bool:
        """Queue content for upload."""
        import uuid
        import sqlite3
        
        conn = sqlite3.connect(self.db_path)
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO cm_upload_jobs (id, content_id, account_id, status, created_at)
            VALUES (?, ?, ?, 'pending', ?)
        """, (str(uuid.uuid4()), content_id, account_id, datetime.now().isoformat()))
        conn.commit()
        conn.close()
        
        log.info(f"Queued upload: {content_id} -> {account_id}")
        return True
    
    # ==================== ANALYTICS ====================
    
    def get_performance(self, days: int = 7) -> dict:
        """Get performance metrics."""
        import sqlite3
        conn = sqlite3.connect(self.db_path)
        cur = conn.cursor()
        
        # Views by channel
        cur.execute("""
            SELECT account_id, SUM(views) as total_views, COUNT(*) as video_count
            FROM cm_analytics
            WHERE created_at >= datetime('now', '-' || ? || ' days')
            GROUP BY account_id
        """, (days,))
        
        by_channel = {}
        for row in cur.fetchall():
            by_channel[row[0]] = {'views': row[1], 'videos': row[2]}
        
        conn.close()
        return by_channel
    
    # ==================== STRATEGIST ====================
    
    def ask_strategist(self, question: str) -> str:
        """Ask the strategist a question."""
        from core.content_manager.strategist import chat
        from core.content_manager.db import CMDatabase
        
        db = CMDatabase(self.db_path)
        result = chat(db, question, workspace_path=self.workspace)
        
        # Extract the response text
        if isinstance(result, dict):
            return result.get('response', str(result))
        return str(result)
    
    # ==================== SCRIPTS ====================
    
    def run_script(self, script_name: str) -> str:
        """Run a Python script."""
        result = subprocess.run(
            [sys.executable, f"{self.workspace}/{script_name}"],
            capture_output=True,
            text=True
        )
        return result.stdout + result.stderr


# Singleton instance
_command_center = None

def get_command_center() -> CommandCenter:
    """Get the command center instance."""
    global _command_center
    if _command_center is None:
        _command_center = CommandCenter()
    return _command_center
