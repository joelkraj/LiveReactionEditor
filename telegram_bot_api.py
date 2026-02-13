"""
Telegram Bot API — full interactive command bot for remote control.

Runs as a long-lived process. Receives Telegram messages and executes
Content Manager, Upload Worker, Editor, and Shorts Factory commands.

Usage:
    python telegram_bot_api.py start --workspace-path "C:\\path\\to\\workspace"
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import signal
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

# Load .env before anything else
from dotenv import load_dotenv
load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(name)s %(levelname)s %(message)s",
)
log = logging.getLogger("telegram_bot_api")

# ---------------------------------------------------------------------------
# Subprocess helpers
# ---------------------------------------------------------------------------

_PROJECT_ROOT = str(Path(__file__).resolve().parent)


def _run_cm(workspace_path: str, command: str, extra_args: list[str] | None = None) -> dict:
    """Run a cm_api.py command and return parsed JSON result."""
    args = [sys.executable, "cm_api.py", command, "--workspace-path", workspace_path]
    if extra_args:
        args.extend(extra_args)
    try:
        result = subprocess.run(
            args, capture_output=True, text=True, timeout=120, cwd=_PROJECT_ROOT,
        )
        for line in reversed(result.stdout.strip().splitlines()):
            line = line.strip()
            if line:
                return json.loads(line)
        return {"success": False, "error": "No output"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def _run_upload(workspace_path: str, command: str, extra_args: list[str] | None = None) -> dict:
    """Run an upload_api.py command and return parsed JSON result."""
    args = [sys.executable, "upload_api.py", command, "--workspace-path", workspace_path]
    if extra_args:
        args.extend(extra_args)
    try:
        result = subprocess.run(
            args, capture_output=True, text=True, timeout=60, cwd=_PROJECT_ROOT,
        )
        for line in reversed(result.stdout.strip().splitlines()):
            line = line.strip()
            if line:
                return json.loads(line)
        return {"success": False, "error": "No output"}
    except Exception as e:
        return {"success": False, "error": str(e)}


# ---------------------------------------------------------------------------
# Process Manager — tracks child processes for uploader, editor, shorts
# ---------------------------------------------------------------------------

class ProcessManager:
    """Manages child processes for long-running services."""

    def __init__(self):
        self._processes: dict[str, subprocess.Popen] = {}

    def start(self, name: str, args: list[str]) -> bool:
        if name in self._processes:
            p = self._processes[name]
            if p.poll() is None:
                return False  # already running
            del self._processes[name]

        proc = subprocess.Popen(
            args, cwd=_PROJECT_ROOT,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        self._processes[name] = proc
        return True

    def stop(self, name: str) -> bool:
        if name not in self._processes:
            return False
        p = self._processes.pop(name)
        if p.poll() is None:
            p.terminate()
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()
        return True

    def is_running(self, name: str) -> bool:
        if name not in self._processes:
            return False
        p = self._processes[name]
        if p.poll() is not None:
            del self._processes[name]
            return False
        return True

    def status_all(self) -> dict[str, bool]:
        return {
            "uploader": self.is_running("uploader"),
            "editor": self.is_running("editor"),
            "shorts_factory": self.is_running("shorts_factory"),
        }

    def stop_all(self):
        for name in list(self._processes.keys()):
            self.stop(name)


# ---------------------------------------------------------------------------
# Enhanced Telegram Bot
# ---------------------------------------------------------------------------

class CMTelegramBot:
    """Full-featured Telegram bot for Content Manager remote control."""

    def __init__(self, workspace_path: str):
        self.workspace_path = workspace_path
        self.bot_token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
        self.chat_id = os.environ.get("TELEGRAM_CHAT_ID", "")
        self.pm = ProcessManager()

    async def run(self):
        if not self.bot_token or not self.chat_id:
            log.error("TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID not set")
            _emit({"success": False, "error": "Telegram not configured"})
            return

        try:
            from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, filters
        except ImportError:
            log.error("python-telegram-bot not installed")
            _emit({"success": False, "error": "python-telegram-bot not installed"})
            return

        app = ApplicationBuilder().token(self.bot_token).build()

        # Register all command handlers
        commands = {
            "start": self._cmd_start,
            "help": self._cmd_help,
            "status": self._cmd_status,
            "accounts": self._cmd_accounts,
            "schedule": self._cmd_schedule,
            "queue": self._cmd_queue,
            "insights": self._cmd_insights,
            "run_cycle": self._cmd_run_cycle,
            "start_uploader": self._cmd_start_uploader,
            "stop_uploader": self._cmd_stop_uploader,
            "start_editor": self._cmd_start_editor,
            "stop_editor": self._cmd_stop_editor,
            "start_shorts": self._cmd_start_shorts,
            "stop_shorts": self._cmd_stop_shorts,
            "scan": self._cmd_scan,
            "classify": self._cmd_classify_all,
            "metadata": self._cmd_metadata_all,
            "cancel": self._cmd_cancel,
            "resume": self._cmd_resume,
        }
        for cmd_name, handler in commands.items():
            app.add_handler(CommandHandler(cmd_name, handler))

        # Free-text → strategist chat
        app.add_handler(MessageHandler(
            filters.TEXT & ~filters.COMMAND, self._handle_chat,
        ))

        log.info("Telegram bot starting with %d commands", len(commands))
        _emit({"success": True, "type": "bot_started"})

        await app.initialize()
        await app.start()
        await app.updater.start_polling()

        try:
            while True:
                await asyncio.sleep(1)
        except asyncio.CancelledError:
            pass
        finally:
            await app.updater.stop()
            await app.stop()
            await app.shutdown()
            self.pm.stop_all()

    def _auth(self, update) -> bool:
        """Only allow messages from the configured chat_id."""
        return str(update.effective_chat.id) == str(self.chat_id)

    # -------------------------------------------------------------------
    # Command handlers
    # -------------------------------------------------------------------

    async def _cmd_start(self, update, context):
        if not self._auth(update): return
        await update.message.reply_text(
            "🤖 <b>LRE Content Manager Bot</b>\n\n"
            "I can control your entire content pipeline remotely.\n"
            "Type /help to see all commands, or just send a message to chat with your AI strategist.",
            parse_mode="HTML",
        )

    async def _cmd_help(self, update, context):
        if not self._auth(update): return
        await update.message.reply_text(
            "🤖 <b>Commands</b>\n"
            "─────────────────\n"
            "<b>Info</b>\n"
            "/status — System status + running services\n"
            "/accounts — Channel list + status\n"
            "/schedule — Upcoming uploads\n"
            "/queue — Upload queue\n"
            "/insights — AI strategy recommendations\n"
            "\n<b>Pipeline</b>\n"
            "/run_cycle — Full: scan → classify → schedule → upload\n"
            "/scan — Scan for new videos\n"
            "/classify — Classify all unclassified\n"
            "/metadata — Generate titles/desc/tags for all\n"
            "\n<b>Services</b>\n"
            "/start_uploader — Start upload worker\n"
            "/stop_uploader — Stop upload worker\n"
            "/start_editor — Start longform batch editor\n"
            "/stop_editor — Stop longform batch editor\n"
            "/start_shorts — Start shorts factory batch\n"
            "/stop_shorts — Stop shorts factory batch\n"
            "\n<b>Jobs</b>\n"
            "/cancel &lt;job_id&gt; — Cancel upload job\n"
            "/resume &lt;job_id&gt; — Resume stuck job\n"
            "\n<b>Chat</b>\n"
            "Just type any message → talks to your AI strategist\n",
            parse_mode="HTML",
        )

    async def _cmd_status(self, update, context):
        if not self._auth(update): return
        await update.message.reply_text("⏳ Checking status...")

        stats = _run_cm(self.workspace_path, "stats")
        jobs = _run_upload(self.workspace_path, "status")
        svc = self.pm.status_all()

        svc_lines = []
        for name, running in svc.items():
            emoji = "🟢" if running else "🔴"
            svc_lines.append(f"  {emoji} {name}")

        msg = (
            f"📊 <b>System Status</b>\n"
            f"{'─' * 25}\n"
        )
        if stats.get("success"):
            msg += (
                f"📦 Content: {stats.get('total_content', 0)}\n"
                f"📺 Accounts: {stats.get('total_accounts', 0)}\n"
                f"📤 Total jobs: {stats.get('total_jobs', 0)}\n"
            )
        if jobs.get("success"):
            for status, count in jobs.get("jobs_by_status", {}).items():
                msg += f"  • {status}: {count}\n"

        msg += f"\n<b>Services</b>\n" + "\n".join(svc_lines) + "\n"
        await update.message.reply_text(msg, parse_mode="HTML")

    async def _cmd_accounts(self, update, context):
        if not self._auth(update): return
        result = _run_cm(self.workspace_path, "list_accounts")
        if not result.get("success"):
            await update.message.reply_text(f"❌ {result.get('error', 'Failed')}")
            return

        accounts = result.get("accounts", [])
        if not accounts:
            await update.message.reply_text("📺 No accounts configured")
            return

        se = {"connected": "🟢", "needs_login": "🟡"}
        msg = f"📺 <b>Accounts</b> ({len(accounts)})\n{'─' * 25}\n"
        for a in accounts:
            emoji = se.get(a["status"], "🔴")
            rules = a.get("schedule_rules", {})
            caps = ""
            if rules:
                caps = f" • {rules.get('max_longs_per_day', '?')}L/{rules.get('max_shorts_per_day', '?')}S per day"
            msg += f"{emoji} <b>{a['name']}</b>\n   {a['status']}{caps}\n"

        await update.message.reply_text(msg, parse_mode="HTML")

    async def _cmd_schedule(self, update, context):
        if not self._auth(update): return
        result = _run_cm(self.workspace_path, "list_content", ["--status", "scheduled"])
        if not result.get("success"):
            await update.message.reply_text(f"❌ {result.get('error', 'Failed')}")
            return

        items = result.get("items", [])
        if not items:
            await update.message.reply_text("📅 Nothing scheduled")
            return

        msg = f"📅 <b>Upcoming Schedule</b> ({len(items)} items)\n{'─' * 25}\n"
        for item in sorted(items, key=lambda x: x.get("scheduled_at", ""))[:10]:
            t = item.get("scheduled_at", "")
            if t:
                try:
                    dt = datetime.fromisoformat(t)
                    t = dt.strftime("%m/%d %H:%M")
                except Exception:
                    pass
            tp = "🎬" if item.get("type") == "longform" else "📱"
            name = item.get("file_name", "?")[:30]
            msg += f"{tp} {t} — {name}\n"

        if len(items) > 10:
            msg += f"\n...and {len(items) - 10} more\n"
        await update.message.reply_text(msg, parse_mode="HTML")

    async def _cmd_queue(self, update, context):
        if not self._auth(update): return
        result = _run_upload(self.workspace_path, "list_jobs")
        if not result.get("success"):
            await update.message.reply_text(f"❌ {result.get('error', 'Failed')}")
            return

        jobs = result.get("jobs", [])
        if not jobs:
            await update.message.reply_text("📤 Queue is empty")
            return

        msg = f"📤 <b>Upload Queue</b> ({len(jobs)})\n{'─' * 25}\n"
        for j in jobs[:8]:
            se = {"queued": "⏳", "running": "▶️", "done": "✅", "failed": "❌"}
            emoji = se.get(j["status"], "⚪")
            step = f" ({j['current_step']})" if j.get("current_step") else ""
            msg += f"{emoji} {j['id'][:8]} — {j['status']}{step}\n"

        await update.message.reply_text(msg, parse_mode="HTML")

    async def _cmd_insights(self, update, context):
        if not self._auth(update): return
        await update.message.reply_text("⏳ Generating insights...")
        result = _run_cm(self.workspace_path, "get_insights")
        if not result.get("success"):
            await update.message.reply_text(f"❌ {result.get('error', 'Failed')}")
            return

        insights = result.get("insights", [])
        if not insights:
            await update.message.reply_text("💡 No insights available")
            return

        pi = {"urgent": "🚨", "high": "⚠️", "medium": "💡", "low": "📊"}
        msg = f"🧠 <b>Strategy Insights</b>\n{'─' * 25}\n"
        for i in insights[:5]:
            emoji = pi.get(i.get("priority", ""), "💡")
            msg += f"\n{emoji} <b>{i['title']}</b>\n{i['message'][:150]}\n"
            if i.get("action"):
                msg += f"→ {i['action'][:100]}\n"

        await update.message.reply_text(msg, parse_mode="HTML")

    # --- Pipeline commands ---

    async def _cmd_run_cycle(self, update, context):
        if not self._auth(update): return
        await update.message.reply_text("🔄 Running full cycle: scan → classify → metadata → schedule → jobs...")
        result = _run_cm(self.workspace_path, "run_cycle")
        if result.get("success"):
            msg = (
                f"✅ <b>Cycle Complete</b>\n"
                f"🔍 Scanned: {result.get('scanned', 0)}\n"
                f"🧠 Classified: {result.get('classified', 0)}\n"
                f"📅 Scheduled: {result.get('scheduled', 0)}\n"
                f"📤 Jobs created: {result.get('jobs_created', 0)}\n"
            )
        else:
            msg = f"❌ Cycle failed: {result.get('error', 'Unknown')}"
        await update.message.reply_text(msg, parse_mode="HTML")

    async def _cmd_scan(self, update, context):
        if not self._auth(update): return
        await update.message.reply_text("🔍 Scanning...")
        result = _run_cm(self.workspace_path, "scan")
        count = result.get("new_items", 0) if result.get("success") else 0
        await update.message.reply_text(f"🔍 Scan complete: {count} new items found")

    async def _cmd_classify_all(self, update, context):
        if not self._auth(update): return
        await update.message.reply_text("🧠 Classifying all content...")
        result = _run_cm(self.workspace_path, "classify_all")
        if result.get("success"):
            await update.message.reply_text(f"🧠 Classified {result.get('classified', 0)} items")
        else:
            await update.message.reply_text(f"❌ {result.get('error', 'Failed')}")

    async def _cmd_metadata_all(self, update, context):
        if not self._auth(update): return
        await update.message.reply_text("📝 Generating metadata for all items without metadata...")
        result = _run_cm(self.workspace_path, "generate_metadata_all")
        if result.get("success"):
            await update.message.reply_text(f"📝 Generated metadata for {result.get('generated', 0)} items")
        else:
            await update.message.reply_text(f"❌ {result.get('error', 'Failed')}")

    # --- Service control ---

    async def _cmd_start_uploader(self, update, context):
        if not self._auth(update): return
        ok = self.pm.start("uploader", [
            sys.executable, "upload_api.py", "run_worker",
            "--workspace-path", self.workspace_path,
        ])
        if ok:
            await update.message.reply_text("▶️ Upload worker started")
        else:
            await update.message.reply_text("⚠️ Upload worker already running")

    async def _cmd_stop_uploader(self, update, context):
        if not self._auth(update): return
        ok = self.pm.stop("uploader")
        await update.message.reply_text("⏹ Upload worker stopped" if ok else "⚠️ No upload worker running")

    async def _cmd_start_editor(self, update, context):
        if not self._auth(update): return
        ok = self.pm.start("editor", [
            sys.executable, "batch_api.py", "start",
            "--workspace-path", self.workspace_path,
        ])
        if ok:
            await update.message.reply_text("▶️ Longform batch editor started")
        else:
            await update.message.reply_text("⚠️ Editor already running")

    async def _cmd_stop_editor(self, update, context):
        if not self._auth(update): return
        ok = self.pm.stop("editor")
        await update.message.reply_text("⏹ Editor stopped" if ok else "⚠️ No editor running")

    async def _cmd_start_shorts(self, update, context):
        if not self._auth(update): return
        ok = self.pm.start("shorts_factory", [
            sys.executable, "sf_batch_api.py", "start",
            "--workspace-path", self.workspace_path,
        ])
        if ok:
            await update.message.reply_text("▶️ Shorts factory batch started")
        else:
            await update.message.reply_text("⚠️ Shorts factory already running")

    async def _cmd_stop_shorts(self, update, context):
        if not self._auth(update): return
        ok = self.pm.stop("shorts_factory")
        await update.message.reply_text("⏹ Shorts factory stopped" if ok else "⚠️ No shorts factory running")

    # --- Job management ---

    async def _cmd_cancel(self, update, context):
        if not self._auth(update): return
        if not context.args:
            await update.message.reply_text("Usage: /cancel <job_id>")
            return
        job_id = context.args[0]
        result = _run_upload(self.workspace_path, "cancel_job", ["--job-id", job_id])
        if result.get("success"):
            await update.message.reply_text(f"✅ Job {job_id} cancelled")
        else:
            await update.message.reply_text(f"❌ {result.get('error', 'Failed')}")

    async def _cmd_resume(self, update, context):
        if not self._auth(update): return
        if not context.args:
            await update.message.reply_text("Usage: /resume <job_id>")
            return
        job_id = context.args[0]
        result = _run_upload(self.workspace_path, "resume_job", ["--job-id", job_id])
        if result.get("success"):
            await update.message.reply_text(f"✅ Job {job_id} resumed")
        else:
            await update.message.reply_text(f"❌ {result.get('error', 'Failed')}")

    # --- Strategist chat (free text) ---

    def _get_db(self):
        """Lazy-load a CMDatabase for direct calls."""
        from core.content_manager.db import CMDatabase
        db_path = str(Path(self.workspace_path) / "lre.db")
        return CMDatabase(db_path)

    async def _handle_chat(self, update, context):
        """Route free-text messages through the Content Strategist.

        Handles proposal approvals/rejections first, then routes to strategist.
        """
        if not self._auth(update): return
        text = update.message.text.strip()
        if not text:
            return

        # Check for proposal approve/reject
        text_lower = text.lower()
        if text_lower.startswith("approve ") or text_lower.startswith("reject "):
            await self._handle_proposal_reply(update, text)
            return

        await update.message.reply_text("🧠 Thinking...")

        try:
            from core.content_manager.strategist import chat
            db = self._get_db()
            result = chat(
                db, text,
                workspace_path=self.workspace_path,
                source="telegram",
            )
            reply = result.get("response", "No response")

            # Telegram has a 4096 char limit — split if needed
            if len(reply) > 4000:
                for i in range(0, len(reply), 4000):
                    chunk = reply[i:i + 4000]
                    await update.message.reply_text(chunk)
            else:
                await update.message.reply_text(reply)

            # Log actions
            actions = result.get("actions_executed", [])
            if actions:
                log.info("Telegram strategist executed %d actions", len(actions))

        except Exception as e:
            log.error("Strategist chat from Telegram failed: %s", e)
            await update.message.reply_text(f"⚠️ Strategist error: {str(e)[:200]}")

    async def _handle_proposal_reply(self, update, text: str):
        """Handle 'approve <id>' or 'reject <id>' proposal replies."""
        parts = text.strip().split(None, 1)
        if len(parts) < 2:
            await update.message.reply_text("Usage: approve <proposal_id> or reject <proposal_id>")
            return

        action_word = parts[0].lower()
        proposal_id = parts[1].strip()

        try:
            from core.content_manager.memory import StrategyMemory
            db = self._get_db()
            mem = StrategyMemory(db)
            proposal = mem.get_proposal(proposal_id)

            if not proposal:
                await update.message.reply_text(f"❌ Proposal {proposal_id} not found")
                return
            if proposal["status"] != "pending":
                await update.message.reply_text(f"⚠️ Proposal {proposal_id} already {proposal['status']}")
                return

            if action_word == "approve":
                # Execute the proposal's actions
                from core.content_manager.strategist import _execute_actions, _format_action_results
                await update.message.reply_text(f"⚡ Executing proposal {proposal_id}...")
                action_results = _execute_actions(db, self.workspace_path, proposal["actions"])
                mem.resolve_proposal(proposal_id, "approved", resolved_by="telegram")

                results_text = _format_action_results(action_results)
                await update.message.reply_text(
                    f"✅ Proposal {proposal_id} approved and executed.\n{results_text}"
                )
            elif action_word == "reject":
                mem.resolve_proposal(proposal_id, "rejected", resolved_by="telegram")
                await update.message.reply_text(f"🚫 Proposal {proposal_id} rejected.")

        except Exception as e:
            log.error("Proposal handling failed: %s", e)
            await update.message.reply_text(f"⚠️ Error: {str(e)[:200]}")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _emit(data):
    """Print JSON to stdout for Tauri to parse."""
    print(json.dumps(data, default=str), flush=True)


def main():
    parser = argparse.ArgumentParser(description="Telegram Bot API")
    parser.add_argument("command", choices=["start"])
    parser.add_argument("--workspace-path", required=True)
    args = parser.parse_args()

    if args.command == "start":
        bot = CMTelegramBot(args.workspace_path)
        try:
            asyncio.run(bot.run())
        except KeyboardInterrupt:
            bot.pm.stop_all()
            log.info("Bot stopped")


if __name__ == "__main__":
    main()
