"""
Video types and dataclasses for LiveReactionEditor Auto Editor.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Literal, Dict, Any
from pathlib import Path


@dataclass
class AudioTrack:
    """
    Represents an audio track in a video file.
    
    Attributes:
        index: Track index in the container
        stream_index: FFmpeg stream index
        codec: Audio codec (e.g., 'aac', 'opus')
        channels: Number of audio channels
        sample_rate: Sample rate in Hz
        bitrate: Bitrate in bps (optional)
        language: Language tag if available
        title: Track title if available
        is_default: Whether this is the default track
    """
    index: int
    stream_index: int
    codec: str = "unknown"
    channels: int = 2
    sample_rate: int = 44100
    bitrate: Optional[int] = None
    language: Optional[str] = None
    title: Optional[str] = None
    is_default: bool = False
    
    def __str__(self) -> str:
        label = self.title or self.language or f"Track {self.index}"
        return f"{label} ({self.codec}, {self.channels}ch, {self.sample_rate}Hz)"


@dataclass
class VideoFile:
    """
    Represents a loaded video file with metadata.
    
    Attributes:
        path: Path to the video file
        duration: Duration in seconds
        width: Video width in pixels
        height: Video height in pixels
        fps: Frames per second
        codec: Video codec (e.g., 'h264', 'vp9')
        bitrate: Video bitrate in bps (optional)
        audio_tracks: List of audio tracks
        container: Container format (e.g., 'mp4', 'mkv')
        file_size: File size in bytes
    """
    path: Path
    duration: float
    width: int
    height: int
    fps: float
    codec: str = "unknown"
    bitrate: Optional[int] = None
    audio_tracks: List[AudioTrack] = field(default_factory=list)
    container: str = "unknown"
    file_size: int = 0
    
    @property
    def aspect_ratio(self) -> float:
        """Calculate aspect ratio (width / height)."""
        return self.width / self.height if self.height > 0 else 0.0
    
    @property
    def frame_count(self) -> int:
        """Estimated total frame count."""
        return int(self.duration * self.fps)
    
    def get_audio_track(self, index: int) -> Optional[AudioTrack]:
        """Get audio track by index."""
        for track in self.audio_tracks:
            if track.index == index:
                return track
        return None
    
    def __str__(self) -> str:
        duration_str = f"{int(self.duration // 60)}:{int(self.duration % 60):02d}"
        return f"{self.path.name} ({self.width}x{self.height}, {duration_str}, {len(self.audio_tracks)} audio tracks)"


@dataclass
class AnalysisResult:
    """
    Result of offline audio/video analysis.
    
    Attributes:
        duration: Total video duration
        rms_timeline: List of (timestamp, mic_rms, desktop_rms) tuples
        silence_intervals: List of (start, end) tuples for silence
        spike_timestamps: List of timestamps where spikes occurred
        activity_changes: List of (timestamp, is_active) state changes
        sample_rate_hz: How often RMS was sampled (e.g., 10 = 10 samples/sec)
    """
    duration: float
    rms_timeline: List[tuple] = field(default_factory=list)
    silence_intervals: List[tuple] = field(default_factory=list)
    spike_timestamps: List[float] = field(default_factory=list)
    activity_changes: List[tuple] = field(default_factory=list)
    sample_rate_hz: float = 10.0


@dataclass
class CutSegment:
    """
    A segment in the cut list.
    
    Attributes:
        start: Start time in seconds
        end: End time in seconds
        keep: Whether to keep this segment in output
        reason: Why this segment was cut/kept
    """
    start: float
    end: float
    keep: bool = True
    reason: str = ""
    
    @property
    def duration(self) -> float:
        return self.end - self.start


@dataclass
class ZoomSegment:
    """
    A zoom segment (instant snap, not animated).
    
    Attributes:
        start: Start time in seconds
        end: End time in seconds
        target: Zoom target (webcam, desktop, full)
        scale: Zoom scale (1.0 = no zoom, 1.5 = 50% zoom)
        crop_x: Left edge of crop region
        crop_y: Top edge of crop region
        crop_w: Width of crop region
        crop_h: Height of crop region
    """
    start: float
    end: float
    target: str = "webcam"
    scale: float = 1.0
    crop_x: int = 0
    crop_y: int = 0
    crop_w: int = 1920
    crop_h: int = 1080
    
    @property
    def duration(self) -> float:
        return self.end - self.start
    
    # Aliases for backwards compatibility
    @property
    def start_time(self) -> float:
        return self.start
    
    @property
    def end_time(self) -> float:
        return self.end



@dataclass
class TriggerEvent:
    """
    A detected desktop reference trigger.
    
    Attributes:
        timestamp: When the trigger was detected
        phrase: The phrase that triggered it
        confidence: Confidence level (high, medium, low)
    """
    timestamp: float
    phrase: str
    confidence: Literal["high", "medium", "low"] = "medium"


@dataclass
class DetectionResult:
    """
    Result of webcam region detection.
    
    Attributes:
        region: Detected region (x, y, width, height)
        confidence: Detection confidence (0-1)
        detection_count: Number of frames where face was detected
        total_frames: Total frames sampled
    """
    region: Optional[tuple] = None  # (x, y, w, h)
    confidence: float = 0.0
    detection_count: int = 0
    total_frames: int = 0
    
    @property
    def is_valid(self) -> bool:
        return self.region is not None and self.confidence > 0.5


@dataclass
class EditPlan:
    """
    Complete edit plan combining cuts and zoom segments.
    
    Attributes:
        source_path: Path to source video
        duration: Original video duration
        output_duration: Duration after cuts
        cuts: Cut segments
        zooms: Zoom segments
        triggers: Detected trigger events
        webcam_region: Detected webcam region
        analysis: Audio analysis results
        config: Export configuration
        created_at: Creation timestamp
    """
    source_path: Path = field(default_factory=Path)
    duration: float = 0.0
    output_duration: float = 0.0
    cuts: List[CutSegment] = field(default_factory=list)
    zooms: List[ZoomSegment] = field(default_factory=list)
    triggers: List[TriggerEvent] = field(default_factory=list)
    webcam_region: Optional[tuple] = None
    analysis: Optional[AnalysisResult] = None
    config: Dict[str, Any] = field(default_factory=dict)
    created_at: str = ""
    
    # Legacy fields for backwards compatibility
    segments: List[ZoomSegment] = field(default_factory=list)
    total_duration: float = 0.0
    original_duration: float = 0.0
    
    def to_dict(self) -> Dict[str, Any]:
        """Serialize to dictionary for JSON export."""
        return {
            "source_path": str(self.source_path),
            "duration": self.duration,
            "output_duration": self.output_duration,
            "cuts": [
                {"start": c.start, "end": c.end, "keep": c.keep, "reason": c.reason}
                for c in self.cuts
            ],
            "zooms": [
                {
                    "start": z.start,
                    "end": z.end,
                    "target": z.target,
                    "scale": z.scale,
                    "crop_x": z.crop_x,
                    "crop_y": z.crop_y,
                    "crop_w": z.crop_w,
                    "crop_h": z.crop_h,
                }
                for z in self.zooms
            ],
            "webcam_region": self.webcam_region,
            "config": self.config,
            "created_at": self.created_at,
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "EditPlan":
        """Deserialize from dictionary."""
        cuts = [
            CutSegment(
                start=c["start"],
                end=c["end"],
                keep=c.get("keep", True),
                reason=c.get("reason", "")
            )
            for c in data.get("cuts", [])
        ]
        zooms = [
            ZoomSegment(
                start=z["start"],
                end=z["end"],
                target=z.get("target", "webcam"),
                scale=z.get("scale", 1.0),
                crop_x=z.get("crop_x", 0),
                crop_y=z.get("crop_y", 0),
                crop_w=z.get("crop_w", 1920),
                crop_h=z.get("crop_h", 1080),
            )
            for z in data.get("zooms", [])
        ]
        return cls(
            source_path=Path(data.get("source_path", "")),
            duration=data.get("duration", 0.0),
            output_duration=data.get("output_duration", 0.0),
            cuts=cuts,
            zooms=zooms,
            webcam_region=tuple(data["webcam_region"]) if data.get("webcam_region") else None,
            config=data.get("config", {}),
            created_at=data.get("created_at", ""),
        )

