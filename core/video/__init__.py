"""
Video processing module for LiveReactionEditor Auto Editor.
"""

from core.video.types import (
    VideoFile,
    AudioTrack,
    AnalysisResult,
    CutSegment,
    ZoomSegment,
    TriggerEvent,
    DetectionResult,
    EditPlan,
)
from core.video.loader import VideoLoader, load_video

__all__ = [
    "VideoFile",
    "AudioTrack",
    "AnalysisResult",
    "CutSegment",
    "ZoomSegment",
    "TriggerEvent",
    "DetectionResult",
    "EditPlan",
    "VideoLoader",
    "load_video",
]
