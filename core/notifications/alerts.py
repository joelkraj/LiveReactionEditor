"""
Alert bridge — connects upload worker events to Telegram notifications.

Listens for worker events and dispatches the appropriate Telegram alert.
Can be used standalone or integrated into the upload worker's event callback.
"""

from __future__ import annotations

import logging
import asyncio
from typing import Any, Dict, Optional

from .telegram_bot import TelegramNotifier

log = logging.getLogger(__name__)


class AlertDispatcher:
    """Dispatches upload worker events to Telegram notifications."""

    def __init__(self, notifier: Optional[TelegramNotifier] = None):
        self.notifier = notifier or TelegramNotifier()

    def handle_event(self, event: Dict[str, Any]):
        """Handle a worker event synchronously (runs async in background).

        This is the callback you pass to UploadWorker(on_event=...).
        """
        if not self.notifier.is_configured:
            return

        event_type = event.get("type", "")

        try:
            loop = asyncio.get_running_loop()
            loop.create_task(self._dispatch(event))
        except RuntimeError:
            # No running loop — run directly
            asyncio.run(self._dispatch(event))

    async def _dispatch(self, event: Dict[str, Any]):
        """Route an event to the appropriate notification."""
        event_type = event.get("type", "")

        if event_type == "job_completed":
            await self.notifier.alert_upload_success(
                file_name=event.get("file_name", "Unknown"),
                account_name=event.get("account_name", "Unknown"),
                video_url=event.get("video_url", ""),
            )

        elif event_type == "job_failed":
            await self.notifier.alert_upload_failed(
                file_name=event.get("file_name", "Unknown"),
                account_name=event.get("account_name", "Unknown"),
                error=event.get("error", "Unknown error"),
                job_id=event.get("job_id", ""),
            )

        elif event_type == "job_needs_action":
            reason = event.get("reason", "")
            screenshot = event.get("screenshot", "")
            account_name = event.get("account_name", "Unknown")
            job_id = event.get("job_id", "")

            if reason == "needs_login":
                await self.notifier.alert_needs_login(
                    account_name, screenshot, job_id,
                )
            elif reason == "needs_captcha":
                await self.notifier.alert_needs_captcha(
                    account_name, screenshot, job_id,
                )
            elif reason == "needs_2fa":
                await self.notifier.alert_needs_2fa(
                    account_name, screenshot, job_id,
                )
            else:
                await self.notifier.send_message(
                    f"⚠️ <b>Action Required</b>\n"
                    f"📺 {account_name}\n"
                    f"Reason: {reason}\n"
                    f"Job: {job_id}",
                )

        elif event_type == "job_retry":
            await self.notifier.send_message(
                f"🔄 <b>Retrying Upload</b>\n"
                f"Job: {event.get('job_id', '')}\n"
                f"Attempt: {event.get('retry', 0)}\n"
                f"Error: {event.get('error', '')[:100]}",
            )

        elif event_type == "worker_started":
            await self.notifier.send_message("▶️ Upload worker started")

        elif event_type == "worker_stopped":
            await self.notifier.send_message("⏹ Upload worker stopped")
