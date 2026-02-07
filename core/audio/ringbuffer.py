"""
Thread-safe ring buffer for audio samples.
Maintains a fixed-duration window of audio with timestamp tracking.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import Optional, Tuple
import numpy as np


@dataclass 
class BufferChunk:
    """A chunk of audio with timestamp."""
    samples: np.ndarray
    start_time: float
    end_time: float


class RingBuffer:
    """
    Thread-safe ring buffer for audio samples.
    
    Features:
    - Thread-safe access with locking
    - Configurable duration
    - Timestamp tracking for each sample
    - Overlap support for Whisper chunking
    - Methods: push(), get_last(), get_all()
    
    Usage:
        buffer = RingBuffer(duration_seconds=30, sample_rate=16000)
        buffer.push(audio_chunk, timestamp=0.0)
        last_10_seconds = buffer.get_last(duration_sec=10.0)
        all_audio = buffer.get_all()
    """
    
    def __init__(self, duration_seconds: float = 30.0, sample_rate: int = 16000):
        """
        Initialize the ring buffer.
        
        Args:
            duration_seconds: Maximum duration to store
            sample_rate: Sample rate in Hz
        """
        self.sample_rate = sample_rate
        self.max_samples = int(duration_seconds * sample_rate)
        
        self._buffer = np.zeros(self.max_samples, dtype=np.float32)
        self._timestamps = np.zeros(self.max_samples, dtype=np.float64)
        self._write_pos = 0
        self._samples_written = 0
        self._lock = threading.Lock()
        
        # Track the timestamp of the oldest and newest sample
        self._oldest_timestamp: float = 0.0
        self._newest_timestamp: float = 0.0
        
    def push(self, samples: np.ndarray, timestamp: Optional[float] = None) -> None:
        """
        Push audio samples into the buffer.
        
        Args:
            samples: Audio samples (float32, 1D)
            timestamp: Timestamp of first sample (seconds). If None, continues from last.
        """
        samples = np.asarray(samples, dtype=np.float32).flatten()
        num_samples = len(samples)
        
        if num_samples == 0:
            return
            
        with self._lock:
            # Calculate timestamps for each sample
            if timestamp is None:
                if self._samples_written > 0:
                    timestamp = self._newest_timestamp + (1.0 / self.sample_rate)
                else:
                    timestamp = 0.0
                    
            sample_times = np.linspace(
                timestamp,
                timestamp + (num_samples - 1) / self.sample_rate,
                num_samples
            )
            
            if num_samples >= self.max_samples:
                # Audio is larger than buffer, only keep the end
                self._buffer[:] = samples[-self.max_samples:]
                self._timestamps[:] = sample_times[-self.max_samples:]
                self._write_pos = 0
                self._samples_written = self.max_samples
            else:
                # Calculate how much wraps around
                end_pos = self._write_pos + num_samples
                
                if end_pos <= self.max_samples:
                    # No wrap needed
                    self._buffer[self._write_pos:end_pos] = samples
                    self._timestamps[self._write_pos:end_pos] = sample_times
                else:
                    # Wrap around
                    first_part = self.max_samples - self._write_pos
                    self._buffer[self._write_pos:] = samples[:first_part]
                    self._timestamps[self._write_pos:] = sample_times[:first_part]
                    self._buffer[:num_samples - first_part] = samples[first_part:]
                    self._timestamps[:num_samples - first_part] = sample_times[first_part:]
                    
                self._write_pos = end_pos % self.max_samples
                self._samples_written = min(self._samples_written + num_samples, self.max_samples)
                
            # Update timestamp range
            self._newest_timestamp = sample_times[-1]
            if self._samples_written == self.max_samples:
                self._oldest_timestamp = self._timestamps[(self._write_pos) % self.max_samples]
            else:
                self._oldest_timestamp = self._timestamps[0]
    
    def get_last(self, duration_sec: float) -> BufferChunk:
        """
        Get the last N seconds of audio.
        
        Args:
            duration_sec: Duration in seconds to retrieve
            
        Returns:
            BufferChunk with samples and timestamp range
        """
        samples_to_read = min(int(duration_sec * self.sample_rate), self._samples_written)
        
        with self._lock:
            if samples_to_read == 0:
                return BufferChunk(
                    samples=np.array([], dtype=np.float32),
                    start_time=0.0,
                    end_time=0.0
                )
                
            # Calculate read position
            read_start = (self._write_pos - samples_to_read) % self.max_samples
            
            if read_start + samples_to_read <= self.max_samples:
                audio = self._buffer[read_start:read_start + samples_to_read].copy()
                times = self._timestamps[read_start:read_start + samples_to_read]
            else:
                # Wrap around
                first_part = self.max_samples - read_start
                audio = np.concatenate([
                    self._buffer[read_start:],
                    self._buffer[:samples_to_read - first_part]
                ])
                times = np.concatenate([
                    self._timestamps[read_start:],
                    self._timestamps[:samples_to_read - first_part]
                ])
                
            return BufferChunk(
                samples=audio,
                start_time=float(times[0]),
                end_time=float(times[-1])
            )
    
    def get_all(self) -> BufferChunk:
        """
        Get all audio in the buffer.
        
        Returns:
            BufferChunk with all samples and timestamp range
        """
        with self._lock:
            if self._samples_written == 0:
                return BufferChunk(
                    samples=np.array([], dtype=np.float32),
                    start_time=0.0,
                    end_time=0.0
                )
                
            return self.get_last(self._samples_written / self.sample_rate)
    
    def get_with_overlap(self, duration_sec: float, overlap_sec: float = 0.5) -> Tuple[BufferChunk, float]:
        """
        Get audio chunk with overlap for Whisper chunking.
        
        Args:
            duration_sec: Main duration to retrieve
            overlap_sec: Extra overlap to add at the start
            
        Returns:
            Tuple of (BufferChunk, overlap_samples) where overlap_samples 
            indicates how many samples are overlap from the previous chunk
        """
        total_duration = duration_sec + overlap_sec
        chunk = self.get_last(total_duration)
        
        overlap_samples = int(overlap_sec * self.sample_rate)
        if len(chunk.samples) < overlap_samples:
            overlap_samples = 0
            
        return chunk, overlap_samples
    
    def clear(self) -> None:
        """Clear the buffer."""
        with self._lock:
            self._buffer.fill(0)
            self._timestamps.fill(0)
            self._write_pos = 0
            self._samples_written = 0
            self._oldest_timestamp = 0.0
            self._newest_timestamp = 0.0
    
    @property
    def duration(self) -> float:
        """Current duration of audio in buffer (seconds)."""
        with self._lock:
            return self._samples_written / self.sample_rate
    
    @property
    def sample_count(self) -> int:
        """Number of samples in buffer."""
        with self._lock:
            return self._samples_written
    
    @property
    def timestamp_range(self) -> Tuple[float, float]:
        """Get (oldest_timestamp, newest_timestamp) in buffer."""
        with self._lock:
            return (self._oldest_timestamp, self._newest_timestamp)
    
    def write(self, audio: np.ndarray) -> None:
        """Alias for push() for backwards compatibility."""
        self.push(audio)
    
    def read(self, duration: Optional[float] = None) -> np.ndarray:
        """Alias for get_last() for backwards compatibility."""
        if duration is None:
            return self.get_all().samples
        return self.get_last(duration).samples
