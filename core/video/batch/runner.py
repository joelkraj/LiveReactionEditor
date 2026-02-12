"""
Batch runner for long-form video processing.

Wraps the existing editor_engine.analyze() and exporter.export() pipeline
to process videos from the inbox queue automatically.

Emits progress as JSON lines to stdout (same pattern as editor_export).
"""

import json
import shutil
import logging
import asyncio
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional, Any

from .config import BatchConfig

log = logging.getLogger(__name__)


def _emit(event_type: str, data: dict):
    """Print a JSON event line to stdout for Tauri to capture."""
    print(json.dumps({"type": event_type, **data}), flush=True)


class BatchRunner:
    """
    Processes batch jobs sequentially using the existing editor engine.

    Reuses core.video.editor_engine.analyze() and core.video.exporter.export()
    without modification.
    """

    def __init__(self, db, workspace_paths: Dict[str, str], workspace_base_path: str):
        self.db = db
        self.workspace_paths = workspace_paths
        self.config = BatchConfig(workspace_base_path)
        self.is_running = False
        self.is_paused = False
        self._current_job_id: Optional[str] = None

    async def run_loop(self):
        """Main processing loop. Runs until stop() is called."""
        self.is_running = True
        self.db.reset_stale_processing()
        _emit("batch_status", {"running": True, "paused": False})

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

        _emit("batch_status", {"running": False, "paused": False})

    def stop(self):
        """Signal the run loop to stop."""
        self.is_running = False

    def pause(self):
        """Pause processing (current job finishes, no new jobs start)."""
        self.is_paused = True
        _emit("batch_status", {"running": True, "paused": True})

    def resume(self):
        """Resume processing."""
        self.is_paused = False
        _emit("batch_status", {"running": True, "paused": False})

    async def _process_job(self, job: dict):
        """Process a single batch job through analyze → export."""
        job_id = job["id"]
        input_file = job["input_file"]
        self._current_job_id = job_id

        log.info("Processing job %s: %s", job_id, input_file)
        self.db.update_status(job_id, "processing")
        _emit("job_update", {"job_id": job_id, "status": "processing", "progress": 0, "stage": "Starting"})

        try:
            # Step 1: Analyze
            _emit("job_update", {"job_id": job_id, "status": "processing", "progress": 5, "stage": "Analyzing"})
            self.db.update_progress(job_id, 5, "Analyzing")

            analysis_result = await asyncio.to_thread(self._run_analyze, input_file)

            if not analysis_result.get("success"):
                raise RuntimeError(analysis_result.get("error", "Analysis failed"))

            _emit("job_update", {"job_id": job_id, "status": "processing", "progress": 40, "stage": "Analysis complete"})
            self.db.update_progress(job_id, 40, "Analysis complete")

            # Step 2: Export
            output_dir = self.workspace_paths.get("longform/edited", "")
            if not output_dir:
                raise RuntimeError("Workspace longform/edited path not configured")

            Path(output_dir).mkdir(parents=True, exist_ok=True)
            input_name = Path(input_file).stem
            date_prefix = datetime.now().strftime("%Y-%m-%d")
            output_filename = f"{date_prefix}_{input_name}_edited.mp4"
            output_path = str(Path(output_dir) / output_filename)

            _emit("job_update", {"job_id": job_id, "status": "processing", "progress": 45, "stage": "Exporting"})
            self.db.update_progress(job_id, 45, "Exporting")

            export_result = await asyncio.to_thread(
                self._run_export, input_file, output_path, analysis_result
            )

            if not export_result.get("success"):
                raise RuntimeError(export_result.get("error", "Export failed"))

            # Step 3: Move raw file to processed/
            processed_dir = self.workspace_paths.get("longform/processed", "")
            if processed_dir:
                Path(processed_dir).mkdir(parents=True, exist_ok=True)
                raw_dest = Path(processed_dir) / Path(input_file).name
                try:
                    shutil.move(input_file, str(raw_dest))
                    log.info("Moved raw file to processed/: %s", raw_dest.name)
                except Exception as move_err:
                    log.warning("Failed to move raw file to processed/: %s", move_err)

            # Step 4: Done
            self.db.update_status(job_id, "completed", output_file=output_path)
            self.db.update_progress(job_id, 100, "Complete")
            _emit("job_update", {"job_id": job_id, "status": "completed", "progress": 100, "stage": "Complete", "output_file": output_path})
            log.info("Job %s completed: %s", job_id, output_path)

        except Exception as e:
            error_msg = str(e)
            log.error("Job %s failed: %s", job_id, error_msg)
            self.db.update_status(job_id, "failed", error_message=error_msg)
            _emit("job_update", {"job_id": job_id, "status": "failed", "progress": 0, "stage": "Failed", "error": error_msg})

        finally:
            self._current_job_id = None

    def _run_analyze(self, video_path: str) -> dict:
        """Run analysis using the existing editor engine."""
        try:
            from core.video.editor_engine import analyze, AnalysisConfig
        except ImportError as e:
            return {"success": False, "error": f"Import failed: {e}"}

        # Use persistent analysis config
        analysis_cfg = self.config.analysis_config
        config = AnalysisConfig(
            silence_threshold_db=analysis_cfg.get("silence_threshold_db", -40.0),
            min_silence_duration=analysis_cfg.get("min_silence_duration", 1.5),
            max_zoom=analysis_cfg.get("max_zoom", 2.5),
            zoom_speed=analysis_cfg.get("zoom_speed", "instant"),
            use_whisper=analysis_cfg.get("use_whisper", False),
            whisper_model_size=analysis_cfg.get("whisper_model_size", "base"),
        )

        # Use persistent webcam regions and track config
        webcam_regions = self.config.webcam_regions
        mic_track = self.config.mic_track
        desktop_track = self.config.desktop_track

        return analyze(
            video_path=video_path,
            mic_track=mic_track,
            desktop_track=desktop_track,
            webcam_regions=webcam_regions,
            config=config,
        )

    def _run_export(self, video_path: str, output_path: str, analysis: dict) -> dict:
        """Run export using the existing exporter."""
        try:
            from core.video.exporter import export
        except ImportError as e:
            return {"success": False, "error": f"Import failed: {e}"}

        try:
            from core.video.loader import VideoLoader
            vid = VideoLoader().load(video_path)
            video_width = vid.width
            video_height = vid.height
        except Exception:
            video_width = 1920
            video_height = 1080

        return export(
            video_path=video_path,
            output_path=output_path,
            segments=analysis.get("segments", []),
            zoom_windows=analysis.get("zoom_windows", []),
            webcam_regions=self.config.webcam_regions,
            mic_track=self.config.mic_track,
            desktop_track=self.config.desktop_track,
            video_width=video_width,
            video_height=video_height,
        )
