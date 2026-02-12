"""
Batch automation configuration management.

Handles persistent settings like webcam regions that should be reused
across all batch processing jobs.
"""

import json
import logging
from pathlib import Path
from typing import List, Dict, Any, Optional

log = logging.getLogger(__name__)


class BatchConfig:
    """Persistent configuration for batch automation."""

    def __init__(self, workspace_path: str):
        self.config_file = Path(workspace_path) / "batch_config.json"
        self._data: Dict[str, Any] = {}
        self.load()

    def load(self):
        """Load config from file."""
        if self.config_file.exists():
            try:
                with open(self.config_file) as f:
                    self._data = json.load(f)
                log.info("Loaded batch config from %s", self.config_file)
            except Exception as e:
                log.error("Failed to load batch config: %s", e)
                self._data = {}
        else:
            self._data = {}

    def save(self):
        """Save config to file."""
        try:
            self.config_file.parent.mkdir(parents=True, exist_ok=True)
            with open(self.config_file, "w") as f:
                json.dump(self._data, f, indent=2)
            log.info("Saved batch config to %s", self.config_file)
        except Exception as e:
            log.error("Failed to save batch config: %s", e)

    @property
    def webcam_regions(self) -> List[Dict[str, Any]]:
        """Get saved webcam regions."""
        return self._data.get("webcam_regions", [])

    @webcam_regions.setter
    def webcam_regions(self, regions: List[Dict[str, Any]]):
        """Set webcam regions."""
        self._data["webcam_regions"] = regions
        self.save()

    @property
    def mic_track(self) -> int:
        """Get mic audio track index."""
        return self._data.get("mic_track", 0)

    @mic_track.setter
    def mic_track(self, value: int):
        self._data["mic_track"] = value
        self.save()

    @property
    def desktop_track(self) -> int:
        """Get desktop audio track index. -1 means none."""
        return self._data.get("desktop_track", 1)

    @desktop_track.setter
    def desktop_track(self, value: int):
        self._data["desktop_track"] = value
        self.save()

    @property
    def analysis_config(self) -> Dict[str, Any]:
        """Get analysis configuration."""
        return self._data.get(
            "analysis_config",
            {
                "silence_threshold_db": -40.0,
                "min_silence_duration": 1.5,
                "max_zoom": 2.5,
                "zoom_speed": "instant",
                "use_whisper": False,
                "whisper_model_size": "base",
            },
        )

    @analysis_config.setter
    def analysis_config(self, config: Dict[str, Any]):
        """Set analysis configuration."""
        self._data["analysis_config"] = config
        self.save()

    def has_webcam_regions(self) -> bool:
        """Check if webcam regions are configured."""
        return bool(self.webcam_regions)

    def clear_webcam_regions(self):
        """Clear webcam regions."""
        self._data.pop("webcam_regions", None)
        self.save()
