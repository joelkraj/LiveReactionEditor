"""
Video file loading and metadata extraction using ffprobe.
"""

from __future__ import annotations

import json
import logging
import subprocess
from pathlib import Path
from typing import Optional, List, Dict, Any

from core.video.types import VideoFile, AudioTrack

log = logging.getLogger(__name__)


def run_ffprobe(path: Path, *args: str) -> Optional[Dict[str, Any]]:
    """
    Run ffprobe and return parsed JSON output.
    
    Args:
        path: Path to media file
        *args: Additional ffprobe arguments
        
    Returns:
        Parsed JSON output or None on failure
    """
    cmd = [
        "ffprobe",
        "-v", "quiet",
        "-print_format", "json",
        *args,
        str(path)
    ]
    
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=30
        )
        
        if result.returncode != 0:
            log.error(f"ffprobe failed: {result.stderr}")
            return None
            
        return json.loads(result.stdout)
        
    except subprocess.TimeoutExpired:
        log.error("ffprobe timed out")
        return None
    except FileNotFoundError:
        log.error("ffprobe not found. Please install FFmpeg.")
        return None
    except json.JSONDecodeError as e:
        log.error(f"Failed to parse ffprobe output: {e}")
        return None


class VideoLoader:
    """
    Loads video files and extracts metadata using ffprobe.
    
    Features:
    - Extract video metadata (duration, resolution, fps, codec)
    - List audio tracks with labels
    - Validate video files
    
    Usage:
        loader = VideoLoader()
        video = loader.load("input.mp4")
        print(f"Duration: {video.duration}s")
        print(f"Audio tracks: {len(video.audio_tracks)}")
    """
    
    def __init__(self):
        """Initialize the video loader."""
        self._check_ffprobe()
    
    def _check_ffprobe(self) -> None:
        """Check if ffprobe is available."""
        try:
            result = subprocess.run(
                ["ffprobe", "-version"],
                capture_output=True,
                text=True,
                timeout=5
            )
            if result.returncode == 0:
                log.debug("ffprobe is available")
            else:
                log.warning("ffprobe returned non-zero exit code")
        except FileNotFoundError:
            log.error("ffprobe not found. Please install FFmpeg.")
        except subprocess.TimeoutExpired:
            log.error("ffprobe version check timed out")
    
    def load(self, path: str | Path) -> VideoFile:
        """
        Load a video file and extract metadata.
        
        Args:
            path: Path to video file
            
        Returns:
            VideoFile with all metadata
            
        Raises:
            FileNotFoundError: If file doesn't exist
            ValueError: If file is not a valid video
        """
        path = Path(path)
        
        if not path.exists():
            raise FileNotFoundError(f"Video file not found: {path}")
        
        if not path.is_file():
            raise ValueError(f"Not a file: {path}")
        
        log.info(f"Loading video: {path}")
        
        # Get format and stream info
        probe_data = run_ffprobe(
            path,
            "-show_format",
            "-show_streams"
        )
        
        if not probe_data:
            raise ValueError(f"Could not read video file: {path}")
        
        # Parse format info
        format_info = probe_data.get("format", {})
        streams = probe_data.get("streams", [])
        
        # Find video stream
        video_stream = None
        for stream in streams:
            if stream.get("codec_type") == "video":
                video_stream = stream
                break
        
        if not video_stream:
            raise ValueError(f"No video stream found in: {path}")
        
        # Extract video metadata
        duration = float(format_info.get("duration", 0))
        width = int(video_stream.get("width", 0))
        height = int(video_stream.get("height", 0))
        
        # Parse FPS (can be fraction like "30/1" or "30000/1001")
        fps_str = video_stream.get("r_frame_rate", "30/1")
        fps = self._parse_fps(fps_str)
        
        codec = video_stream.get("codec_name", "unknown")
        bitrate = int(format_info.get("bit_rate", 0)) if format_info.get("bit_rate") else None
        container = format_info.get("format_name", "unknown").split(",")[0]
        file_size = int(format_info.get("size", 0))
        
        # Extract audio tracks
        audio_tracks = self._extract_audio_tracks(streams)
        
        video_file = VideoFile(
            path=path,
            duration=duration,
            width=width,
            height=height,
            fps=fps,
            codec=codec,
            bitrate=bitrate,
            audio_tracks=audio_tracks,
            container=container,
            file_size=file_size
        )
        
        log.info(f"Loaded: {video_file}")
        return video_file
    
    def _parse_fps(self, fps_str: str) -> float:
        """Parse FPS from fraction string like '30/1' or '30000/1001'."""
        try:
            if "/" in fps_str:
                num, denom = fps_str.split("/")
                return float(num) / float(denom)
            return float(fps_str)
        except (ValueError, ZeroDivisionError):
            log.warning(f"Could not parse FPS: {fps_str}, defaulting to 30")
            return 30.0
    
    def _extract_audio_tracks(self, streams: List[Dict]) -> List[AudioTrack]:
        """Extract audio track information from streams."""
        audio_tracks = []
        audio_index = 0
        
        for stream in streams:
            if stream.get("codec_type") != "audio":
                continue
            
            # Get track metadata
            tags = stream.get("tags", {})
            
            track = AudioTrack(
                index=audio_index,
                stream_index=stream.get("index", 0),
                codec=stream.get("codec_name", "unknown"),
                channels=stream.get("channels", 2),
                sample_rate=int(stream.get("sample_rate", 44100)),
                bitrate=int(stream.get("bit_rate")) if stream.get("bit_rate") else None,
                language=tags.get("language"),
                title=tags.get("title"),
                is_default=stream.get("disposition", {}).get("default", 0) == 1
            )
            
            audio_tracks.append(track)
            audio_index += 1
            
            log.debug(f"Found audio track: {track}")
        
        return audio_tracks
    
    def get_audio_track(self, video: VideoFile, index: int) -> Optional[AudioTrack]:
        """
        Get a specific audio track by index.
        
        Args:
            video: Loaded VideoFile
            index: Track index (0-based)
            
        Returns:
            AudioTrack if found, None otherwise
        """
        return video.get_audio_track(index)
    
    def list_audio_tracks(self, path: str | Path) -> List[AudioTrack]:
        """
        List audio tracks without fully loading the video.
        
        Args:
            path: Path to video file
            
        Returns:
            List of AudioTrack objects
        """
        path = Path(path)
        
        probe_data = run_ffprobe(
            path,
            "-show_streams",
            "-select_streams", "a"
        )
        
        if not probe_data:
            return []
        
        return self._extract_audio_tracks(probe_data.get("streams", []))
    
    def validate(self, path: str | Path) -> bool:
        """
        Check if a file is a valid video.
        
        Args:
            path: Path to file
            
        Returns:
            True if valid video, False otherwise
        """
        path = Path(path)
        
        if not path.exists() or not path.is_file():
            return False
        
        probe_data = run_ffprobe(
            path,
            "-show_streams",
            "-select_streams", "v"
        )
        
        if not probe_data:
            return False
        
        streams = probe_data.get("streams", [])
        return len(streams) > 0


# Convenience function
def load_video(path: str | Path) -> VideoFile:
    """Load a video file. Convenience wrapper for VideoLoader.load()."""
    return VideoLoader().load(path)
