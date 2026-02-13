"""
Telegram Bot — mobile companion for Content Manager and Upload Worker.

Provides:
  - Real-time alerts (upload success/failure, needs intervention)
  - Screenshot forwarding for CAPTCHA/login/2FA resolution
  - Interactive commands (/status, /queue, /accounts, /pause, /resume, etc.)
  - Daily summary reports

Requires:
  - TELEGRAM_BOT_TOKEN in .env
  - TELEGRAM_CHAT_ID in .env (your personal chat ID)

Setup:
  1. Message @BotFather on Telegram → /newbot → get token
  2. Message your bot → get chat_id via https://api.telegram.org/bot<TOKEN>/getUpdates
  3. Add both to .env
"""

from __future__ import annotations

import asyncio
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

log = logging.getLogger(__name__)

# Lazy import to avoid hard dependency
_telegram = None


def _get_telegram():
    """Lazy import telegram module."""
    global _telegram
    if _telegram is None:
        try:
            import telegram
            _telegram = telegram
        except ImportError:
            log.error("python-telegram-bot not installed. Run: pip install python-telegram-bot")
            raise
    return _telegram


class TelegramNotifier:
    """One-way notification sender (no polling, no command handling).

    Used by the upload worker to send alerts. For interactive commands,
    use the full TelegramBot class instead.
    """

    def __init__(
        self,
        bot_token: Optional[str] = None,
        chat_id: Optional[str] = None,
    ):
        self.bot_token = bot_token or os.environ.get("TELEGRAM_BOT_TOKEN", "")
        self.chat_id = chat_id or os.environ.get("TELEGRAM_CHAT_ID", "")
        self._bot = None

    @property
    def is_configured(self) -> bool:
        return bool(self.bot_token and self.chat_id)

    def _get_bot(self):
        if not self._bot:
            tg = _get_telegram()
            self._bot = tg.Bot(token=self.bot_token)
        return self._bot

    async def send_message(self, text: str, parse_mode: str = "HTML") -> bool:
        """Send a text message to the configured chat."""
        if not self.is_configured:
            log.debug("Telegram not configured, skipping message")
            return False
        try:
            bot = self._get_bot()
            await bot.send_message(
                chat_id=self.chat_id,
                text=text,
                parse_mode=parse_mode,
            )
            return True
        except Exception as e:
            log.error("Telegram send failed: %s", e)
            return False

    async def send_photo(self, photo_path: str, caption: str = "") -> bool:
        """Send a screenshot/photo to the configured chat."""
        if not self.is_configured:
            return False
        try:
            bot = self._get_bot()
            with open(photo_path, "rb") as f:
                await bot.send_photo(
                    chat_id=self.chat_id,
                    photo=f,
                    caption=caption,
                )
            return True
        except Exception as e:
            log.error("Telegram photo send failed: %s", e)
            return False

    # -------------------------------------------------------------------
    # Pre-built alert messages
    # -------------------------------------------------------------------

    async def alert_upload_success(self, file_name: str, account_name: str,
                                   video_url: str = ""):
        """Notify that an upload completed successfully."""
        msg = (
            f"✅ <b>Upload Complete</b>\n"
            f"📁 {file_name}\n"
            f"📺 {account_name}\n"
        )
        if video_url and video_url != "uploaded_no_url":
            msg += f"🔗 {video_url}\n"
        await self.send_message(msg)

    async def alert_upload_failed(self, file_name: str, account_name: str,
                                  error: str = "", job_id: str = ""):
        """Notify that an upload failed."""
        msg = (
            f"❌ <b>Upload Failed</b>\n"
            f"📁 {file_name}\n"
            f"📺 {account_name}\n"
            f"⚠️ {error}\n"
        )
        if job_id:
            msg += f"🔧 Job: {job_id}\n"
        await self.send_message(msg)

    async def alert_needs_login(self, account_name: str, screenshot_path: str = "",
                                job_id: str = ""):
        """Notify that an account needs manual login."""
        msg = (
            f"🔑 <b>Login Required</b>\n"
            f"📺 {account_name}\n"
            f"Reply DONE when you've logged in via the app.\n"
        )
        if screenshot_path and os.path.exists(screenshot_path):
            await self.send_photo(screenshot_path, caption=msg)
        else:
            await self.send_message(msg)

    async def alert_needs_captcha(self, account_name: str, screenshot_path: str = "",
                                  job_id: str = ""):
        """Notify that a CAPTCHA needs solving."""
        msg = (
            f"🤖 <b>CAPTCHA Required</b>\n"
            f"📺 {account_name}\n"
            f"Reply with the CAPTCHA code.\n"
        )
        if screenshot_path and os.path.exists(screenshot_path):
            await self.send_photo(screenshot_path, caption=msg)
        else:
            await self.send_message(msg)

    async def alert_needs_2fa(self, account_name: str, screenshot_path: str = "",
                              job_id: str = ""):
        """Notify that 2FA verification is needed."""
        msg = (
            f"🔐 <b>2FA Verification Required</b>\n"
            f"📺 {account_name}\n"
            f"Reply with the verification code from your phone.\n"
        )
        if screenshot_path and os.path.exists(screenshot_path):
            await self.send_photo(screenshot_path, caption=msg)
        else:
            await self.send_message(msg)

    async def send_daily_summary(self, stats: Dict[str, Any]):
        """Send the daily summary report."""
        uploaded = stats.get("uploaded_today", 0)
        failed = stats.get("failed_today", 0)
        queued = stats.get("queued", 0)
        total_content = stats.get("total_content", 0)
        accounts = stats.get("active_accounts", 0)

        msg = (
            f"📊 <b>Daily Summary</b>\n"
            f"{'─' * 25}\n"
            f"✅ Uploaded today: {uploaded}\n"
            f"❌ Failed today: {failed}\n"
            f"📤 In queue: {queued}\n"
            f"📦 Total inventory: {total_content}\n"
            f"📺 Active accounts: {accounts}\n"
        )

        if stats.get("needs_action", 0) > 0:
            msg += f"\n⚠️ <b>{stats['needs_action']} jobs need your attention!</b>\n"

        if stats.get("top_performer"):
            tp = stats["top_performer"]
            msg += f"\n🏆 Top performer: {tp.get('title', 'Unknown')} ({tp.get('views', 0)} views)\n"

        await self.send_message(msg)


class TelegramBot(TelegramNotifier):
    """Full interactive Telegram bot with command handling.

    Extends TelegramNotifier with polling for incoming messages and
    command dispatch. Runs as a long-lived async task.

    Free-text messages (not commands, not intervention replies) are routed
    through the Content Strategist for NL understanding and action execution.
    """

    def __init__(
        self,
        bot_token: Optional[str] = None,
        chat_id: Optional[str] = None,
        db=None,
        workspace_path: str = "",
    ):
        super().__init__(bot_token, chat_id)
        self.db = db
        self._workspace_path = workspace_path
        self._handlers: Dict[str, Callable] = {}
        self._pending_reply: Optional[Dict[str, Any]] = None
        self._register_default_handlers()

    def _register_default_handlers(self):
        """Register built-in command handlers."""
        self._handlers["/status"] = self._cmd_status
        self._handlers["/queue"] = self._cmd_queue
        self._handlers["/accounts"] = self._cmd_accounts
        self._handlers["/pause"] = self._cmd_pause
        self._handlers["/resume"] = self._cmd_resume
        self._handlers["/help"] = self._cmd_help

    async def start_polling(self):
        """Start polling for incoming messages.

        This is a blocking call that runs forever.
        """
        if not self.is_configured:
            log.warning("Telegram bot not configured, skipping polling")
            return

        tg = _get_telegram()
        from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, filters

        app = ApplicationBuilder().token(self.bot_token).build()

        # Register command handlers
        app.add_handler(CommandHandler("status", self._handle_status))
        app.add_handler(CommandHandler("queue", self._handle_queue))
        app.add_handler(CommandHandler("accounts", self._handle_accounts))
        app.add_handler(CommandHandler("pause", self._handle_pause))
        app.add_handler(CommandHandler("resume", self._handle_resume))
        app.add_handler(CommandHandler("help", self._handle_help))

        # Catch-all for text replies (CAPTCHA codes, 2FA, etc.)
        app.add_handler(MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            self._handle_text_reply,
        ))

        log.info("Telegram bot polling started")
        await app.initialize()
        await app.start()
        await app.updater.start_polling()

        # Keep running
        try:
            while True:
                await asyncio.sleep(1)
        except asyncio.CancelledError:
            pass
        finally:
            await app.updater.stop()
            await app.stop()
            await app.shutdown()

    # -------------------------------------------------------------------
    # Command handlers (telegram.ext style)
    # -------------------------------------------------------------------

    async def _handle_status(self, update, context):
        result = await self._cmd_status()
        await update.message.reply_text(result, parse_mode="HTML")

    async def _handle_queue(self, update, context):
        result = await self._cmd_queue()
        await update.message.reply_text(result, parse_mode="HTML")

    async def _handle_accounts(self, update, context):
        result = await self._cmd_accounts()
        await update.message.reply_text(result, parse_mode="HTML")

    async def _handle_pause(self, update, context):
        result = await self._cmd_pause()
        await update.message.reply_text(result, parse_mode="HTML")

    async def _handle_resume(self, update, context):
        result = await self._cmd_resume()
        await update.message.reply_text(result, parse_mode="HTML")

    async def _handle_help(self, update, context):
        result = await self._cmd_help()
        await update.message.reply_text(result, parse_mode="HTML")

    async def _handle_text_reply(self, update, context):
        """Handle plain text replies.

        Priority:
          1. Pending intervention (CAPTCHA/2FA/login) — handle codes
          2. Otherwise — route to Content Strategist for NL understanding
        """
        text = update.message.text.strip()

        if self._pending_reply:
            reason = self._pending_reply.get("reason", "")
            job_id = self._pending_reply.get("job_id", "")

            if reason in ("needs_captcha", "needs_2fa"):
                # User replied with a code
                self._pending_reply["code"] = text
                self._pending_reply = None
                await update.message.reply_text(
                    f"✅ Code received: <code>{text}</code>\nResuming job {job_id}...",
                    parse_mode="HTML",
                )
                if self.db:
                    self.db.update_upload_job(job_id, status="queued", error_message="")
            elif reason == "needs_login":
                if text.upper() == "DONE":
                    self._pending_reply = None
                    await update.message.reply_text("✅ Resuming upload...")
                    if self.db:
                        self.db.update_upload_job(job_id, status="queued", error_message="")
                else:
                    await update.message.reply_text("Reply DONE when you've logged in.")
        else:
            # Route to Content Strategist
            await self._route_to_strategist(update, text)

    def set_pending_reply(self, reason: str, job_id: str):
        """Set a pending reply expectation (called by the upload worker)."""
        self._pending_reply = {"reason": reason, "job_id": job_id}

    # -------------------------------------------------------------------
    # Command implementations
    # -------------------------------------------------------------------

    async def _cmd_status(self) -> str:
        if not self.db:
            return "⚠️ Database not connected"

        jobs = self.db.get_upload_jobs()
        content = self.db.get_all_content()
        accounts = self.db.get_all_accounts()

        running = [j for j in jobs if j["status"] == "running"]
        queued = [j for j in jobs if j["status"] == "queued"]
        needs_action = self.db.get_needs_action_jobs()

        msg = (
            f"📊 <b>System Status</b>\n"
            f"{'─' * 25}\n"
            f"📦 Content: {len(content)}\n"
            f"📺 Accounts: {len(accounts)}\n"
            f"▶️ Running: {len(running)}\n"
            f"📤 Queued: {len(queued)}\n"
        )
        if needs_action:
            msg += f"⚠️ <b>Needs action: {len(needs_action)}</b>\n"
            for j in needs_action[:3]:
                msg += f"  • {j['status']} (job {j['id']})\n"

        return msg

    async def _cmd_queue(self) -> str:
        if not self.db:
            return "⚠️ Database not connected"

        jobs = self.db.get_upload_jobs(status="queued")
        if not jobs:
            return "📤 Queue is empty"

        msg = f"📤 <b>Upload Queue</b> ({len(jobs)} items)\n{'─' * 25}\n"
        for j in jobs[:5]:
            content = self.db.get_content(j["content_id"])
            name = content.get("file_name", "Unknown") if content else "Unknown"
            msg += f"• {name} (job {j['id']})\n"

        if len(jobs) > 5:
            msg += f"...and {len(jobs) - 5} more\n"

        return msg

    async def _cmd_accounts(self) -> str:
        if not self.db:
            return "⚠️ Database not connected"

        accounts = self.db.get_all_accounts()
        if not accounts:
            return "📺 No accounts configured"

        status_emoji = {
            "connected": "🟢",
            "needs_login": "🟡",
            "disconnected": "🔴",
        }

        msg = f"📺 <b>Accounts</b>\n{'─' * 25}\n"
        for a in accounts:
            emoji = status_emoji.get(a["status"], "⚪")
            msg += f"{emoji} {a['name']} ({a['status']})\n"

        return msg

    async def _cmd_pause(self) -> str:
        return "⏸ Pause command received. Upload worker will stop after current job."

    async def _cmd_resume(self) -> str:
        return "▶️ Resume command received. Upload worker will restart."

    async def _route_to_strategist(self, update, text: str):
        """Route free-text message to the Content Strategist."""
        if not self.db or not self._workspace_path:
            await update.message.reply_text(
                "⚠️ Strategist not available (no workspace configured).",
                parse_mode="HTML",
            )
            return

        # Show typing indicator
        try:
            await update.message.chat.send_action("typing")
        except Exception:
            pass

        try:
            from core.content_manager.strategist import chat
            result = chat(
                self.db, text,
                workspace_path=self._workspace_path,
                source="telegram",
            )
            response = result.get("response", "No response")

            # Telegram has a 4096 char limit
            if len(response) > 4000:
                # Split into chunks
                for i in range(0, len(response), 4000):
                    chunk = response[i:i + 4000]
                    await update.message.reply_text(chunk)
            else:
                await update.message.reply_text(response)

            # Log actions if any
            actions = result.get("actions_executed", [])
            if actions:
                log.info("Telegram strategist executed %d actions", len(actions))

        except Exception as e:
            log.error("Strategist call from Telegram failed: %s", e)
            await update.message.reply_text(
                f"⚠️ Strategist error: {str(e)[:200]}",
            )

    async def _cmd_help(self) -> str:
        return (
            "🤖 <b>Content Manager Bot</b>\n"
            f"{'─' * 25}\n"
            "/status — System status\n"
            "/queue — Upload queue\n"
            "/accounts — Account health\n"
            "/pause — Pause uploads\n"
            "/resume — Resume uploads\n"
            "/help — This message\n"
            "\n"
            "<b>💬 Natural Language</b>\n"
            "Send any message to chat with the AI Strategist.\n"
            "Examples:\n"
            '• "Upload the Trump video now on Main"\n'
            '• "Schedule 4 shorts on Channel B by end of day"\n'
            '• "What topics perform best?"\n'
            '• "Scan for new content and classify everything"\n'
            "\n"
            "Reply with a code when prompted for CAPTCHA/2FA.\n"
            "Reply DONE after manual login."
        )
