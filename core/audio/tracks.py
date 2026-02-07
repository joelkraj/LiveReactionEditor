"""
Audio track extraction from video files using FFmpeg.
Extracts specific audio tracks to numpy arrays for analysis.
"""

from __future__ import annotations

import logging
import subprocess
import tempfile
from pathlib import Path
from typing import Optional, Union
import numpy as np

log = logging.getLogger(__name__)


def extract_audio_track(
    video_path: Union[str, Path],
    track_index: int = 0,
    sample_rate: int = 16000,
    mono: bool = True,
    normalize: bool = True,
) -> np.ndarray:
    """
    Extract an audio track from a video file to a numpy array.
    
    Uses FFmpeg to extract and convert the audio to the desired format.
    
    Args:
        video_path: Path to video file
        track_index: Audio track index (0-based)
        sample_rate: Target sample rate (default 16kHz for Whisper)
        mono: Convert to mono if True
        normalize: Normalize audio to float32 range [-1, 1]
        
    Returns:
        numpy array of audio samples (float32)
        
    Raises:
        FileNotFoundError: If video file doesn't exist
        ValueError: If track doesn't exist or extraction fails
    """
    video_path = Path(video_path)
    
    if not video_path.exists():
        raise FileNotFoundError(f"Video file not found: {video_path}")
    
    log.info(f"Extracting audio track {track_index} from {video_path.name}")
    
    # Build FFmpeg command
    channels = 1 if mono else 2
    
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp_file:
        tmp_path = Path(tmp_file.name)
    
    try:
        cmd = [
            "ffmpeg",
            "-y",  # Overwrite output
            "-i", str(video_path),
            "-map", f"0:a:{track_index}",  # Select specific audio track
            "-acodec", "pcm_f32le",  # 32-bit float PCM
            "-ar", str(sample_rate),  # Resample
            "-ac", str(channels),  # Channels
            "-vn",  # No video
            str(tmp_path)
        ]
        
        log.debug(f"Running: {' '.join(cmd)}")
        
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=300  # 5 minute timeout for long videos
        )
        
        if result.returncode != 0:
            # Check for common errors
            if "Stream map" in result.stderr and "does not match" in result.stderr:
                raise ValueError(f"Audio track {track_index} does not exist in video")
            if "Invalid stream specifier" in result.stderr:
                raise ValueError(f"Invalid audio track index: {track_index}")
            
            log.error(f"FFmpeg stderr: {result.stderr}")
            raise ValueError(f"FFmpeg failed to extract audio: {result.stderr[:500]}")
        
        # Read the WAV file
        audio = _read_wav_float32(tmp_path)
        
        if normalize and len(audio) > 0:
            # Normalize to [-1, 1] if not already
            max_val = np.max(np.abs(audio))
            if max_val > 0:
                audio = audio / max_val
        
        log.info(f"Extracted {len(audio) / sample_rate:.1f}s of audio ({len(audio)} samples)")
        return audio
        
    except subprocess.TimeoutExpired:
        log.error("FFmpeg timed out during extraction")
        raise ValueError("Audio extraction timed out")
    except FileNotFoundError:
        log.error("FFmpeg not found. Please install FFmpeg.")
        raise
    finally:
        # Clean up temp file
        if tmp_path.exists():
            tmp_path.unlink()


def _read_wav_float32(path: Path) -> np.ndarray:
    """
    Read a WAV file as float32 numpy array.
    
    Assumes the file is already in float32 PCM format.
    """
    import wave
    import struct
    
    try:
        with wave.open(str(path), 'rb') as wav:
            n_channels = wav.getnchannels()
            n_frames = wav.getnframes()
            sample_width = wav.getsampwidth()
            
            # Read raw bytes
            raw_data = wav.readframes(n_frames)
            
            # Convert to numpy
            if sample_width == 4:  # 32-bit float
                audio = np.frombuffer(raw_data, dtype=np.float32)
            elif sample_width == 2:  # 16-bit int
                audio = np.frombuffer(raw_data, dtype=np.int16).astype(np.float32) / 32768.0
            else:
                raise ValueError(f"Unsupported sample width: {sample_width}")
            
            # Convert stereo to mono by averaging channels
            if n_channels == 2:
                audio = audio.reshape(-1, 2).mean(axis=1)
            elif n_channels > 2:
                audio = audio.reshape(-1, n_channels).mean(axis=1)
            
            return audio.astype(np.float32)
            
    except wave.Error as e:
        log.error(f"Failed to read WAV file: {e}")
        raise ValueError(f"Invalid WAV file: {e}")


class AudioTrackExtractor:
    """
    Extracts audio tracks from video files.
    
    Features:
    - Extract specific tracks by index
    - Resample to target sample rate (default 16kHz)
    - Mono conversion
    - Duration limiting for long videos
    
    Usage:
        extractor = AudioTrackExtractor(sample_rate=16000)
        mic_audio = extractor.extract(video_path, track_index=0)
        desktop_audio = extractor.extract(video_path, track_index=1)
    """
    
    def __init__(
        self,
        sample_rate: int = 16000,
        mono: bool = True,
    ):
        """
        Initialize the extractor.
        
        Args:
            sample_rate: Target sample rate (default 16kHz for Whisper)
            mono: Convert to mono
        """
        self.sample_rate = sample_rate
        self.mono = mono
        self._check_ffmpeg()
    
    def _check_ffmpeg(self) -> None:
        """Check if FFmpeg is available."""
        try:
            result = subprocess.run(
                ["ffmpeg", "-version"],
                capture_output=True,
                text=True,
                timeout=5
            )
            if result.returncode == 0:
                log.debug("FFmpeg is available")
        except FileNotFoundError:
            log.error("FFmpeg not found. Please install FFmpeg.")
        except subprocess.TimeoutExpired:
            log.warning("FFmpeg version check timed out")
    
    def extract(
        self,
        video_path: Union[str, Path],
        track_index: int = 0,
        start_time: Optional[float] = None,
        duration: Optional[float] = None,
    ) -> np.ndarray:
        """
        Extract an audio track from a video file.
        
        Args:
            video_path: Path to video file
            track_index: Audio track index (0-based)
            start_time: Start time in seconds (optional)
            duration: Duration to extract in seconds (optional)
            
        Returns:
            numpy array of audio samples (float32, mono)
        """
        video_path = Path(video_path)
        
        if not video_path.exists():
            raise FileNotFoundError(f"Video file not found: {video_path}")
        
        # Build FFmpeg command with optional time limiting
        channels = 1 if self.mono else 2
        
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp_file:
            tmp_path = Path(tmp_file.name)
        
        try:
            cmd = ["ffmpeg", "-y"]
            
            # Add input seeking (before -i for faster seeking)
            if start_time is not None:
                cmd.extend(["-ss", str(start_time)])
            
            cmd.extend(["-i", str(video_path)])
            
            # Duration limiting (after -i)
            if duration is not None:
                cmd.extend(["-t", str(duration)])
            
            cmd.extend([
                "-map", f"0:a:{track_index}",
                "-acodec", "pcm_f32le",
                "-ar", str(self.sample_rate),
                "-ac", str(channels),
                "-vn",
                str(tmp_path)
            ])
            
            log.debug(f"Running: {' '.join(cmd)}")
            
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=300
            )
            
            if result.returncode != 0:
                if "does not exist" in result.stderr or "Invalid stream" in result.stderr:
                    raise ValueError(f"Audio track {track_index} not found")
                raise ValueError(f"FFmpeg failed: {result.stderr[:500]}")
            
            audio = _read_wav_float32(tmp_path)
            
            log.info(f"Extracted {len(audio) / self.sample_rate:.1f}s audio from track {track_index}")
            return audio
            
        finally:
            if tmp_path.exists():
                tmp_path.unlink()
    
    def get_duration(self, video_path: Union[str, Path]) -> float:
        """Get total duration of video in seconds."""
        cmd = [
            "ffprobe",
            "-v", "quiet",
            "-show_entries", "format=duration",
            "-of", "csv=p=0",
            str(video_path)
        ]
        
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=10
            )
            
            if result.returncode == 0 and result.stdout.strip():
                return float(result.stdout.strip())
            return 0.0
            
        except (subprocess.TimeoutExpired, ValueError):
            return 0.0
