"""
Content Manager Cycle — single function that runs the full pipeline.

Steps:
  1. Scan for new content
  2. Classify unclassified items (Whisper + LLM)
  3. Generate metadata for classified items without metadata
  4. Schedule unscheduled items with metadata
  5. Create upload jobs for items past their scheduled time

Can be triggered manually or on a timer.
"""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from .db import CMDatabase
from .scanner import scan_directories

log = logging.getLogger(__name__)


def run_full_cycle(
    db: CMDatabase,
    workspace_path: str,
    classify: bool = True,
    generate_metadata: bool = True,
    schedule: bool = True,
    create_jobs: bool = True,
) -> Dict[str, Any]:
    """Run the full Content Manager cycle.

    Args:
        db: Database instance
        workspace_path: Workspace base directory
        classify: Whether to run AI classification
        generate_metadata: Whether to generate upload metadata
        schedule: Whether to auto-schedule content
        create_jobs: Whether to create upload jobs for due items

    Returns:
        Summary dict with counts for each step.
    """
    results: Dict[str, Any] = {
        "scanned": 0,
        "classified": 0,
        "metadata_generated": 0,
        "scheduled": 0,
        "jobs_created": 0,
        "errors": [],
    }

    # Step 1: Scan for new content
    log.info("CM Cycle: Step 1 — Scanning directories...")
    try:
        results["scanned"] = scan_directories(db, workspace_path)
    except Exception as e:
        log.error("Scan failed: %s", e)
        results["errors"].append(f"Scan: {e}")

    # Step 2: Classify unclassified content
    if classify:
        log.info("CM Cycle: Step 2 — Classifying content...")
        try:
            results["classified"] = _classify_all(db)
        except Exception as e:
            log.error("Classification failed: %s", e)
            results["errors"].append(f"Classify: {e}")

    # Step 3: Generate metadata
    if generate_metadata:
        log.info("CM Cycle: Step 3 — Generating metadata...")
        try:
            results["metadata_generated"] = _generate_all_metadata(db)
        except Exception as e:
            log.error("Metadata generation failed: %s", e)
            results["errors"].append(f"Metadata: {e}")

    # Step 4: Schedule
    if schedule:
        log.info("CM Cycle: Step 4 — Scheduling content...")
        try:
            from .scheduler import auto_schedule_all
            sched_result = auto_schedule_all(db)
            results["scheduled"] = sched_result.get("scheduled", 0)
        except Exception as e:
            log.error("Scheduling failed: %s", e)
            results["errors"].append(f"Schedule: {e}")

    # Step 5: Create upload jobs for due items
    if create_jobs:
        log.info("CM Cycle: Step 5 — Creating upload jobs...")
        try:
            results["jobs_created"] = _create_due_upload_jobs(db)
        except Exception as e:
            log.error("Job creation failed: %s", e)
            results["errors"].append(f"Jobs: {e}")

    log.info("CM Cycle complete: scanned=%d classified=%d metadata=%d scheduled=%d jobs=%d errors=%d",
             results["scanned"], results["classified"],
             results["metadata_generated"], results["scheduled"],
             results["jobs_created"], len(results["errors"]))

    return results


# Cache for multimodal media between classify → metadata steps
_media_cache: Dict[str, Dict[str, Any]] = {}


def _classify_all(db: CMDatabase) -> int:
    """Classify all unclassified content. Returns count classified."""
    from .classifier import classify_content

    items = db.get_unclassified_content()
    if not items:
        return 0

    count = 0
    for item in items:
        try:
            result = classify_content(
                video_path=item["file_path"],
                content_type=item["type"],
                duration=item.get("duration_seconds", 0) or 0,
            )
            if result:
                # Cache frames/audio for metadata generation step
                _media_cache[item["id"]] = {
                    "_frames": result.pop("_frames", []),
                    "_audio_clips": result.pop("_audio_clips", []),
                }
                transcript = result.pop("transcript", "")
                db.update_content(
                    item["id"],
                    status="classified",
                    transcript=transcript,
                    classification=json.dumps(result),
                )
                count += 1
                log.info("Classified: %s → %s", item["file_name"], result.get("topic"))
            else:
                db.update_content(item["id"], error_message="Classification failed")
        except Exception as e:
            log.error("Failed to classify %s: %s", item["file_name"], e)
            db.update_content(item["id"], error_message=str(e))

    return count


def _generate_all_metadata(db: CMDatabase) -> int:
    """Generate metadata for all classified items without metadata. Returns count."""
    from pathlib import Path
    from .metadata import generate_metadata, rename_content_file

    items = db.get_all_content(status="classified")
    if not items:
        return 0

    count = 0
    for item in items:
        # Skip items that already have metadata
        if item.get("metadata"):
            continue

        # Need classification to generate metadata
        if not item.get("classification"):
            continue

        try:
            classification = json.loads(item["classification"])
            transcript = item.get("transcript", "")

            # Reuse cached frames/audio from classification step
            cached = _media_cache.pop(item["id"], {})

            metadata = generate_metadata(
                content_type=item["type"],
                duration=item.get("duration_seconds", 0) or 0,
                classification=classification,
                transcript=transcript,
                frames=cached.get("_frames"),
                audio_clips=cached.get("_audio_clips"),
            )

            if metadata:
                db.update_content(item["id"], metadata=json.dumps(metadata))
                count += 1
                log.info("Metadata generated: %s", item["file_name"])
                # Rename file to match metadata title
                new_path = rename_content_file(item["file_path"], metadata)
                if new_path:
                    db.update_content(item["id"], file_path=new_path, file_name=Path(new_path).name)
        except Exception as e:
            log.error("Failed to generate metadata for %s: %s", item["file_name"], e)

    # Clear any remaining cache entries
    _media_cache.clear()
    return count


def _create_due_upload_jobs(db: CMDatabase) -> int:
    """Create upload jobs for scheduled content that is due now.

    Content is "due" if its scheduled_at time has passed.
    Only creates a job if one doesn't already exist for that content.
    """
    now = datetime.now(timezone.utc).isoformat()

    scheduled_items = db.get_all_content(status="scheduled")
    if not scheduled_items:
        return 0

    # Get existing job content IDs to avoid duplicates
    existing_jobs = db.get_upload_jobs()
    job_content_ids = {j["content_id"] for j in existing_jobs
                       if j["status"] not in ("failed",)}

    count = 0
    for item in scheduled_items:
        if item["id"] in job_content_ids:
            continue

        scheduled_at = item.get("scheduled_at", "")
        if not scheduled_at or scheduled_at > now:
            continue  # not due yet

        account_id = item.get("account_id")
        if not account_id:
            continue

        job_id = db.create_upload_job(item["id"], account_id)
        db.update_content(item["id"], status="uploading")
        count += 1
        log.info("Created upload job %s for %s", job_id, item["file_name"])

    return count
