"""
Batch runner for Shorts Factory automation.

Processes videos from the inbox queue automatically:
  1. Analyze session (probe, extract audio, detect clips)
  2. Export ALL detected clips as 9:16 shorts

Emits progress as JSON lines to stdout for Tauri to capture.
"""

import json
import shutil
import logging
import asyncio
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Optional, Any

log = logging.getLogger(__name__)


def _emit(event_type: str, data: dict):
    """Print a JSON event line to stdout for Tauri to capture."""
    print(json.dumps({"type": event_type, **data}), flush=True)


class SFBatchRunner:
    """
    Processes Shorts Factory batch jobs sequentially.

    Reuses core.shorts_factory.factory_api for analyze + export.
    """

    def __init__(self, db, workspace_path: str, default_config: Optional[Dict[str, Any]] = None):
        self.db = db
        self.workspace_path = workspace_path
        self.default_config = default_config or {
            "mic_track": 0,
            "desktop_track": 1,
            "mic_volume": 1.0,
            "desktop_volume": 0.8,
            "enable_captions": True,
            "enable_face_zoom": True,
            "caption_font_size": 80,
            "caption_font_name": "Komika Axis",
            "whisper_model_size": "base",
            "desktop_fill": "wstretch",
            "auto_detect_player": False,  # Optional UI toggle for dynamic player size
        }
        self.is_running = False
        self.is_paused = False
        self._current_job_id: Optional[str] = None

    async def run_loop(self):
        """Main processing loop. Runs until stop() is called."""
        self.is_running = True
        self.db.reset_stale_processing()
        _emit("sf_batch_status", {"running": True, "paused": False})

        while self.is_running:
            if self.is_paused:
                await asyncio.sleep(1)
                continue

            pending = self.db.get_pending_jobs()
            if not pending:
                await asyncio.sleep(2)
                continue

            job = pending[0]
            await self._process_job(job)

        _emit("sf_batch_status", {"running": False, "paused": False})

    def stop(self):
        """Signal the run loop to stop."""
        self.is_running = False

    def pause(self):
        """Pause processing (current job finishes, no new jobs start)."""
        self.is_paused = True
        _emit("sf_batch_status", {"running": True, "paused": True})

    def resume(self):
        """Resume processing."""
        self.is_paused = False
        _emit("sf_batch_status", {"running": True, "paused": False})

    async def _process_job(self, job: dict):
        """Process a single batch job through analyze → export all clips."""
        job_id = job["id"]
        video_path = job["input_file"]
        marker_path = job.get("marker_path")
        self._current_job_id = job_id

        mic_track = self.default_config.get("mic_track", 0)
        desktop_track = self.default_config.get("desktop_track", 1)
        mic_volume = self.default_config.get("mic_volume", 1.0)
        desktop_volume = self.default_config.get("desktop_volume", 0.8)

        log.info("Processing SF job %s: %s (markers: %s)", job_id, video_path, marker_path)
        self.db.update_status(job_id, "processing")
        _emit("sf_job_update", {
            "job_id": job_id, "status": "processing",
            "progress": 0, "stage": "Starting",
        })

        try:
            # Step 1: Analyze session
            _emit("sf_job_update", {
                "job_id": job_id, "status": "processing",
                "progress": 5, "stage": "Analyzing session...",
            })
            self.db.update_progress(job_id, 5, "Analyzing")

            session_id, clips = await asyncio.to_thread(
                self._run_analyze, video_path, marker_path, mic_track, desktop_track
            )

            if not session_id:
                raise RuntimeError("Analysis returned no session")

            clip_count = len(clips)
            log.info("Analysis complete: session=%s, %d clips", session_id, clip_count)
            self.db.update_progress(job_id, 50, f"Analysis complete — {clip_count} clips")
            _emit("sf_job_update", {
                "job_id": job_id, "status": "processing",
                "progress": 50, "stage": f"Analysis complete — {clip_count} clips",
                "session_id": session_id, "clip_count": clip_count,
            })

            if clip_count == 0:
                log.warning("No clips detected for job %s, marking complete", job_id)
                self.db.update_status(job_id, "completed", session_id=session_id)
                self.db.update_progress(job_id, 100, "No clips detected")
                _emit("sf_job_update", {
                    "job_id": job_id, "status": "completed",
                    "progress": 100, "stage": "No clips detected",
                    "session_id": session_id, "clips_exported": 0,
                })
                return

            # Step 2: Export ALL clips
            _emit("sf_job_update", {
                "job_id": job_id, "status": "exporting",
                "progress": 55, "stage": f"Exporting {clip_count} clips...",
            })
            self.db.update_progress(job_id, 55, "Exporting clips")

            exported = await asyncio.to_thread(
                self._run_export, session_id, mic_track, desktop_track,
                mic_volume, desktop_volume, self.default_config
            )

            # Step 3: Move raw video + markers to processed/
            processed_dir = Path(self.workspace_path) / "shorts_factory" / "processed"
            processed_dir.mkdir(parents=True, exist_ok=True)

            moved_video_path = None
            moved_marker_path = None

            for raw_file, kind in [(video_path, "video"), (marker_path, "marker")]:
                if raw_file and Path(raw_file).is_file():
                    dest = processed_dir / Path(raw_file).name
                    try:
                        shutil.move(raw_file, str(dest))
                        log.info("Moved to processed/: %s", dest.name)
                        if kind == "video":
                            moved_video_path = str(dest)
                        else:
                            moved_marker_path = str(dest)
                    except Exception as move_err:
                        log.warning("Failed to move %s to processed/: %s",
                                    Path(raw_file).name, move_err)

            # Persist moved source paths so future manual exports work.
            if moved_video_path or moved_marker_path:
                from .session_db import SFDatabase
                session_db = SFDatabase(str(Path(self.workspace_path) / "lre.db"))
                updates = {}
                if moved_video_path:
                    updates["file_path"] = moved_video_path
                if moved_marker_path:
                    updates["marker_path"] = moved_marker_path
                session_db.update_session(session_id, **updates)

            # Step 4: Done
            self.db.update_status(
                job_id, "completed",
                session_id=session_id,
                clips_exported=exported,
                total_clips=clip_count,
            )
            self.db.update_progress(job_id, 100, "Complete")
            _emit("sf_job_update", {
                "job_id": job_id, "status": "completed",
                "progress": 100, "stage": f"Exported {exported}/{clip_count} clips",
                "session_id": session_id, "clips_exported": exported,
            })
            log.info("SF job %s completed: %d/%d clips exported", job_id, exported, clip_count)

        except Exception as e:
            error_msg = str(e)
            log.error("SF job %s failed: %s", job_id, error_msg)
            self.db.update_status(job_id, "failed", error_message=error_msg)
            _emit("sf_job_update", {
                "job_id": job_id, "status": "failed",
                "progress": 0, "stage": "Failed", "error": error_msg,
            })

        finally:
            self._current_job_id = None

    def _run_analyze(self, video_path: str, marker_path: Optional[str],
                     mic_track: int, desktop_track: int):
        """Run analysis using the existing Shorts Factory pipeline."""
        from .ingest import probe_video, validate_session_input
        from .audio_detector import extract_rms_timeline
        from .clip_detector import detect_clips
        from .hotkey_logger import load_markers
        from .session_db import SFDatabase

        import os

        # Validate
        is_valid, msg, probe_info = validate_session_input(video_path)
        if not is_valid:
            raise RuntimeError(f"Validation failed: {msg}")

        total_duration = probe_info["duration"]
        fps = int(probe_info.get("fps", 30))

        # Load markers
        recording_start_offset = 0.0
        markers = []
        if marker_path and os.path.isfile(marker_path):
            markers = load_markers(marker_path)
            try:
                import json as _json
                with open(marker_path, "r") as f:
                    marker_data = _json.load(f)
                recording_start_offset = marker_data.get("recording_start_offset", 0.0)
            except Exception:
                pass
        log.info("Loaded %d markers from %s (offset=%.1fs)",
                 len(markers), marker_path or "none", recording_start_offset)

        # Create session in DB
        db_path = os.path.join(self.workspace_path, "lre.db")
        db = SFDatabase(db_path)
        session_id = db.create_session(video_path, marker_path)
        db.update_session(session_id, status="analyzing", duration=total_duration)

        # Extract audio RMS
        mic_rms = extract_rms_timeline(video_path, mic_track, fps)
        if not mic_rms:
            raise RuntimeError(f"Failed to extract mic audio from track {mic_track}")

        desktop_rms = extract_rms_timeline(video_path, desktop_track, fps)
        if not desktop_rms:
            raise RuntimeError(f"Failed to extract desktop audio from track {desktop_track}")

        # Detect clips
        clips = detect_clips(
            mic_rms=mic_rms,
            desktop_rms=desktop_rms,
            markers=markers,
            total_duration=total_duration,
            fps=fps,
            recording_start_offset=recording_start_offset,
        )

        # Store clips
        db.add_clips(session_id, clips)
        db.update_session(
            session_id,
            status="analyzed",
            clip_count=len(clips),
            analyzed_at=datetime.now(timezone.utc).isoformat(),
        )

        return session_id, clips

    def _run_export(self, session_id: str, mic_track: int, desktop_track: int,
                    mic_volume: float, desktop_volume: float) -> int:
        """Export all detected clips for a session. Returns count of successful exports."""
        import os
        from .compositor import export_clips_batch
        from .session_db import SFDatabase

        db_path = os.path.join(self.workspace_path, "lre.db")
        db = SFDatabase(db_path)
        session = db.get_session(session_id)
        if not session:
            raise RuntimeError(f"Session {session_id} not found")

        clips = db.get_clips(session_id)
        if not clips:
            return 0

        video_path = session["file_path"]
        if not Path(video_path).is_file():
            processed_candidate = (Path(self.workspace_path) / "shorts_factory" /
                                   "processed" / Path(video_path).name)
            if processed_candidate.is_file():
                video_path = str(processed_candidate)
                db.update_session(session_id, file_path=video_path)
                log.info("Using processed source for export: %s", video_path)
            else:
                raise RuntimeError(f"Source video not found for session {session_id}: {video_path}")

        output_dir = os.path.join(self.workspace_path, "shorts_factory", "exported")

        db.update_session(session_id, status="exporting")

        results = export_clips_batch(
            video_path=video_path,
            clips=clips,
            output_dir=output_dir,
            session_id=session_id,
            mic_track=mic_track,
            desktop_track=desktop_track,
            mic_volume=mic_volume,
            desktop_volume=desktop_volume,
            enable_captions=self.default_config.get("enable_captions", True),
            enable_face_zoom=self.default_config.get("enable_face_zoom", True),
            caption_font_size=self.default_config.get("caption_font_size", 80),
            caption_font_name=self.default_config.get("caption_font_name", "Komika Axis"),
            whisper_model_size=self.default_config.get("whisper_model_size", "base"),
            desktop_fill=self.default_config.get("desktop_fill", "blur"),
            auto_detect_player=self.default_config.get("auto_detect_player", False),
        )

        # Update clip statuses
        for result in results:
            if result["success"]:
                db.update_clip(result["clip_id"], status="exported",
                               export_path=result["output_path"])

        exported = sum(1 for r in results if r["success"])
        db.update_session(session_id, status="analyzed")
        return exported
