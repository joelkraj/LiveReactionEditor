"""
Upload Worker — sequential job processor using Playwright.

Processes one upload job at a time from the queue. On intervention
(login/CAPTCHA/2FA), pauses the job and waits for human resolution
via the UI or Telegram bot.

Runs as a long-lived process spawned by Tauri.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from datetime import datetime, timezone
from typing import Any, Callable, Dict, Optional

log = logging.getLogger(__name__)


class UploadWorker:
    """Sequential upload job processor."""

    def __init__(
        self,
        db,
        workspace_path: str,
        on_event: Optional[Callable[[Dict[str, Any]], None]] = None,
    ):
        self.db = db
        self.workspace_path = workspace_path
        self.on_event = on_event or (lambda e: None)
        self.is_running = False
        self._current_job_id: Optional[str] = None

        # Telegram notifications
        self._telegram = None
        try:
            from ..notifications.telegram_bot import TelegramNotifier
            t = TelegramNotifier()
            if t.is_configured:
                self._telegram = t
                log.info("Telegram notifications enabled for upload worker")
        except Exception:
            pass

    def _emit(self, event_type: str, **kwargs):
        """Emit an event for UI/Telegram consumption."""
        event = {"type": event_type, **kwargs}
        self.on_event(event)

    async def run(self, poll_interval: float = 10.0):
        """Main worker loop — poll for queued jobs and process them.

        Args:
            poll_interval: Seconds between queue checks when idle.
        """
        self.is_running = True
        self._emit("worker_started")
        log.info("Upload worker started")

        try:
            while self.is_running:
                job = self.db.get_next_queued_job()
                if job:
                    await self._process_job(job)
                else:
                    await asyncio.sleep(poll_interval)
        except asyncio.CancelledError:
            log.info("Upload worker cancelled")
        finally:
            self.is_running = False
            self._emit("worker_stopped")
            log.info("Upload worker stopped")

    def stop(self):
        """Signal the worker to stop after the current job."""
        self.is_running = False

    async def _process_job(self, job: Dict[str, Any]):
        """Process a single upload job."""
        job_id = job["id"]
        content_id = job["content_id"]
        account_id = job["account_id"]
        self._current_job_id = job_id

        log.info("Processing upload job %s (content=%s, account=%s)",
                 job_id, content_id, account_id)

        # Get content and account info
        content = self.db.get_content(content_id)
        account = self.db.get_account(account_id)

        if not content or not account:
            self.db.update_upload_job(
                job_id, status="failed",
                error_message="Content or account not found",
                completed_at=datetime.now(timezone.utc).isoformat(),
            )
            self._emit("job_failed", job_id=job_id, error="Content or account not found")
            return

        # Parse metadata
        metadata = {}
        if content.get("metadata"):
            try:
                metadata = json.loads(content["metadata"])
            except (json.JSONDecodeError, TypeError):
                pass

        # Append custom description text from account settings
        if account.get("description_append"):
            base_desc = metadata.get("description", "")
            append_text = account["description_append"].strip()
            if base_desc and not base_desc.endswith("\n"):
                base_desc += "\n\n"
            metadata["description"] = base_desc + append_text

        # Select a title (use balanced by default)
        if "title" not in metadata:
            metadata["title"] = metadata.get("title_balanced",
                                             metadata.get("title_clickbait",
                                                          content.get("file_name", "Untitled")))

        # Default to public visibility
        if "visibility" not in metadata:
            metadata["visibility"] = "public"

        # Inject content_type and video_path for thumbnail step
        metadata["content_type"] = content.get("type", "")
        metadata["video_path"] = content.get("file_path", "")
        metadata["content_id"] = content_id

        # Update job status
        now = datetime.now(timezone.utc).isoformat()
        self.db.update_upload_job(job_id, status="running", started_at=now)
        self._emit("job_started", job_id=job_id, content_id=content_id, account_id=account_id)

        # Get resume point
        resume_from = job.get("last_success_step")

        try:
            video_url = await self._run_playwright_upload(
                account_id=account_id,
                video_path=content["file_path"],
                metadata=metadata,
                job_id=job_id,
                resume_from=resume_from,
            )

            # Success
            self.db.update_upload_job(
                job_id, status="done",
                completed_at=datetime.now(timezone.utc).isoformat(),
            )
            self.db.update_content(
                content_id,
                status="uploaded",
                uploaded_at=datetime.now(timezone.utc).isoformat(),
                youtube_video_id=video_url,
            )
            self.db.update_account(account_id, last_login_at=now)

            self._emit("job_completed", job_id=job_id, video_url=video_url)
            log.info("Upload job %s completed: %s", job_id, video_url)

            # ----------------------------------------
            # Cross-Platform Posting (TikTok, Instagram)
            # ----------------------------------------
            cross_post_results = []
            
            # Check if content has cross-platform flags
            cross_post = metadata.get("cross_post", {})
            
            if cross_post.get("tiktok"):
                tiktok_result = await self._upload_to_tiktok(
                    content, metadata, job_id
                )
                cross_post_results.append(("tiktok", tiktok_result))
            
            if cross_post.get("instagram"):
                ig_result = await self._upload_to_instagram(
                    content, metadata, job_id
                )
                cross_post_results.append(("instagram", ig_result))
            
            # Store cross-post results
            if cross_post_results:
                self.db.update_content(
                    content_id,
                    cross_post_results=json.dumps(cross_post_results),
                )

            # Telegram: upload success
            if self._telegram:
                try:
                    asyncio.ensure_future(self._telegram.alert_upload_success(
                        file_name=content.get("file_name", "Unknown"),
                        account_name=account.get("name", "Unknown"),
                        video_url=video_url,
                    ))
                except Exception:
                    pass

        except _NeedsInterventionError as e:
            # Pause for human help
            self.db.update_upload_job(
                job_id,
                status=e.reason,
                current_step=e.step,
                last_success_step=e.last_step,
                artifact_path=e.screenshot,
                error_message=str(e),
            )
            self._emit(
                "job_needs_action",
                job_id=job_id,
                reason=e.reason,
                screenshot=e.screenshot,
                account_name=account.get("name", "Unknown"),
            )
            log.warning("Job %s needs intervention: %s", job_id, e.reason)

            # Telegram: intervention needed
            if self._telegram:
                try:
                    alert_fn = {
                        "needs_login": self._telegram.alert_needs_login,
                        "needs_captcha": self._telegram.alert_needs_captcha,
                        "needs_2fa": self._telegram.alert_needs_2fa,
                    }.get(e.reason)
                    if alert_fn:
                        asyncio.ensure_future(alert_fn(
                            account_name=account.get("name", "Unknown"),
                            screenshot_path=e.screenshot,
                            job_id=job_id,
                        ))
                    else:
                        asyncio.ensure_future(self._telegram.send_message(
                            f"⚠️ <b>Upload Needs Help</b>\n"
                            f"📺 {account.get('name', 'Unknown')}\n"
                            f"Reason: {e.reason}\n"
                            f"Job: {job_id}"
                        ))
                except Exception:
                    pass

        except Exception as e:
            # Retry or fail
            retry_count = job.get("retry_count", 0) + 1
            max_retries = job.get("max_retries", 3)

            if retry_count < max_retries:
                self.db.update_upload_job(
                    job_id, status="queued",
                    retry_count=retry_count,
                    error_message=str(e),
                )
                log.warning("Job %s failed (retry %d/%d): %s",
                            job_id, retry_count, max_retries, e)
                self._emit("job_retry", job_id=job_id, retry=retry_count, error=str(e))
            else:
                self.db.update_upload_job(
                    job_id, status="failed",
                    retry_count=retry_count,
                    error_message=str(e),
                    completed_at=datetime.now(timezone.utc).isoformat(),
                )
                self.db.update_content(content_id, status="scheduled",
                                       error_message=f"Upload failed: {e}")
                log.error("Job %s failed permanently: %s", job_id, e)
                self._emit("job_failed", job_id=job_id, error=str(e))

                # Telegram: permanent failure
                if self._telegram:
                    try:
                        asyncio.ensure_future(self._telegram.alert_upload_failed(
                            file_name=content.get("file_name", "Unknown"),
                            account_name=account.get("name", "Unknown"),
                            error=str(e),
                            job_id=job_id,
                        ))
                    except Exception:
                        pass

        finally:
            self._current_job_id = None

    async def _run_playwright_upload(
        self,
        account_id: str,
        video_path: str,
        metadata: Dict[str, Any],
        job_id: str,
        resume_from: Optional[str] = None,
    ) -> str:
        """Run the Playwright upload flow.

        Returns the video URL on success.
        Raises _NeedsInterventionError or RuntimeError on failure.
        """
        from playwright.async_api import async_playwright
        from .profiles import get_profile_dir, CHROME_USER_AGENT
        from .adapters.youtube import upload_video, NeedsIntervention

        profile_dir = get_profile_dir(self.workspace_path, account_id)
        last_successful_step = resume_from

        async with async_playwright() as p:
            context = await p.chromium.launch_persistent_context(
                user_data_dir=profile_dir,
                headless=False,
                viewport={"width": 1280, "height": 800},
                user_agent=CHROME_USER_AGENT,
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--no-sandbox",
                ],
            )

            try:
                page = context.pages[0] if context.pages else await context.new_page()

                def on_step(step_name):
                    nonlocal last_successful_step
                    self.db.update_upload_job(
                        job_id,
                        current_step=step_name,
                        last_success_step=last_successful_step,
                    )
                    self._emit("job_step", job_id=job_id, step=step_name)
                    last_successful_step = step_name

                video_url = await upload_video(
                    page=page,
                    video_path=video_path,
                    metadata=metadata,
                    workspace_path=self.workspace_path,
                    job_id=job_id,
                    resume_from=resume_from,
                    on_step=on_step,
                )

                return video_url

            except NeedsIntervention as e:
                raise _NeedsInterventionError(
                    reason=e.reason,
                    step=last_successful_step or "check_login",
                    last_step=last_successful_step,
                    screenshot=e.screenshot_path,
                )

            finally:
                await context.close()

    # ----------------------------------------
    # Cross-Platform Upload Helpers
    # ----------------------------------------

    async def _upload_to_tiktok(
        self,
        content: Dict[str, Any],
        metadata: Dict[str, Any],
        job_id: str,
    ) -> Dict[str, Any]:
        """Upload to TikTok."""
        try:
            from playwright.async_api import async_playwright
            from .adapters.tiktok import tiktok_upload
            from .profiles import get_profile_dir

            video_path = content.get("file_path")
            if not video_path:
                return {"success": False, "error": "No video file"}

            # Get TikTok profile
            tiktok_profile = metadata.get("cross_post", {}).get("tiktok_profile", "default")
            profile_dir = get_profile_dir(self.workspace_path, f"tiktok_{tiktok_profile}")

            async with async_playwright() as p:
                context = await p.chromium.launch_persistent_context(
                    user_data_dir=profile_dir,
                    headless=False,
                    viewport={"width": 1280, "height": 800},
                )

                try:
                    page = context.pages[0] if context.pages else await context.new_page()

                    result = await tiktok_upload(
                        page=page,
                        video_path=video_path,
                        metadata={
                            "caption": metadata.get("title", ""),
                            "hashtags": metadata.get("tags", []),
                            "visibility": metadata.get("visibility", "public"),
                        },
                        workspace_path=self.workspace_path,
                        job_id=f"{job_id}_tiktok",
                    )

                    log.info("TikTok upload succeeded: %s", result)
                    return {"success": True, "url": result}

                finally:
                    await context.close()

        except Exception as e:
            log.error("TikTok upload failed: %s", e)
            return {"success": False, "error": str(e)}

    async def _upload_to_instagram(
        self,
        content: Dict[str, Any],
        metadata: Dict[str, Any],
        job_id: str,
    ) -> Dict[str, Any]:
        """Upload to Instagram."""
        try:
            from playwright.async_api import async_playwright
            from .adapters.instagram import instagram_upload
            from .profiles import get_profile_dir

            video_path = content.get("file_path")
            if not video_path:
                return {"success": False, "error": "No video file"}

            # Get Instagram profile
            ig_profile = metadata.get("cross_post", {}).get("instagram_profile", "default")
            profile_dir = get_profile_dir(self.workspace_path, f"instagram_{ig_profile}")

            async with async_playwright() as p:
                context = await p.chromium.launch_persistent_context(
                    user_data_dir=profile_dir,
                    headless=False,
                    viewport={"width": 1280, "height": 800},
                )

                try:
                    page = context.pages[0] if context.pages else await context.new_page()

                    result = await instagram_upload(
                        page=page,
                        video_path=video_path,
                        metadata={
                            "caption": metadata.get("title", ""),
                            "hashtags": metadata.get("tags", []),
                            "title": metadata.get("title", ""),
                        },
                        workspace_path=self.workspace_path,
                        job_id=f"{job_id}_instagram",
                    )

                    log.info("Instagram upload succeeded: %s", result)
                    return {"success": True, "url": result}

                finally:
                    await context.close()

        except Exception as e:
            log.error("Instagram upload failed: %s", e)
            return {"success": False, "error": str(e)}


class _NeedsInterventionError(Exception):
    """Internal error for intervention states."""
    def __init__(self, reason: str, step: str, last_step: str, screenshot: str):
        self.reason = reason
        self.step = step
        self.last_step = last_step
        self.screenshot = screenshot
        super().__init__(f"Needs {reason} at step {step}")
