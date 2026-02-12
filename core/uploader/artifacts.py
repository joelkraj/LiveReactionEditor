"""
Artifact capture for upload failures — screenshots and HTML snapshots.

When the uploader encounters an error or needs human intervention,
it captures the current browser state as evidence for debugging.

Artifacts are saved to: workspace/uploader/artifacts/<job_id>/
"""

from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

log = logging.getLogger(__name__)


def get_artifact_dir(workspace_path: str, job_id: str) -> str:
    """Get/create the artifact directory for an upload job."""
    artifact_dir = os.path.join(workspace_path, "uploader", "artifacts", job_id)
    Path(artifact_dir).mkdir(parents=True, exist_ok=True)
    return artifact_dir


async def capture_screenshot(
    page,
    workspace_path: str,
    job_id: str,
    label: str = "error",
) -> Optional[str]:
    """Capture a screenshot of the current page state.

    Args:
        page: Playwright page
        workspace_path: Workspace base path
        job_id: Upload job ID
        label: Descriptive label for the screenshot

    Returns:
        Path to the saved screenshot, or None on failure.
    """
    try:
        artifact_dir = get_artifact_dir(workspace_path, job_id)
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        filename = f"{label}_{timestamp}.png"
        filepath = os.path.join(artifact_dir, filename)

        await page.screenshot(path=filepath, full_page=False)
        log.info("Screenshot saved: %s", filepath)
        return filepath

    except Exception as e:
        log.error("Failed to capture screenshot: %s", e)
        return None


async def capture_html(
    page,
    workspace_path: str,
    job_id: str,
    label: str = "error",
) -> Optional[str]:
    """Capture the page HTML for debugging.

    Returns:
        Path to the saved HTML file, or None on failure.
    """
    try:
        artifact_dir = get_artifact_dir(workspace_path, job_id)
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        filename = f"{label}_{timestamp}.html"
        filepath = os.path.join(artifact_dir, filename)

        html = await page.content()
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(html)

        log.info("HTML snapshot saved: %s", filepath)
        return filepath

    except Exception as e:
        log.error("Failed to capture HTML: %s", e)
        return None
