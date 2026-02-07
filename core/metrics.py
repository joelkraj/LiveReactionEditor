"""
Performance metrics logging for LiveReactionEditor.

Provides timing decorators and metrics collection for:
- Whisper transcription latency
- Chat generation latency
- WebSocket message delivery
- Video analysis time
- FFmpeg export time
"""

import time
import logging
import functools
from typing import Callable, Any, Dict, List
from dataclasses import dataclass, field
from collections import defaultdict
import threading

log = logging.getLogger(__name__)


@dataclass
class MetricsSample:
    """Single metrics sample."""
    name: str
    duration_ms: float
    timestamp: float


@dataclass
class MetricsStats:
    """Aggregated metrics statistics."""
    name: str
    count: int
    total_ms: float
    min_ms: float
    max_ms: float
    avg_ms: float


class PerformanceMetrics:
    """
    Thread-safe performance metrics collector.
    
    Usage:
        metrics = PerformanceMetrics()
        
        @metrics.timed("whisper_transcribe")
        def transcribe(audio):
            ...
        
        # Or manually:
        with metrics.timer("chat_generate"):
            generate_chat()
        
        # Get stats:
        stats = metrics.get_stats("whisper_transcribe")
    """
    
    _instance = None
    _lock = threading.Lock()
    
    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._samples = defaultdict(list)
                    cls._instance._sample_lock = threading.Lock()
        return cls._instance
    
    def record(self, name: str, duration_ms: float):
        """Record a metrics sample."""
        sample = MetricsSample(
            name=name,
            duration_ms=duration_ms,
            timestamp=time.time()
        )
        with self._sample_lock:
            self._samples[name].append(sample)
            
            # Keep only last 1000 samples per metric
            if len(self._samples[name]) > 1000:
                self._samples[name] = self._samples[name][-1000:]
        
        # Log if latency exceeds threshold
        if duration_ms > 500:
            log.warning(f"High latency [{name}]: {duration_ms:.1f}ms")
        else:
            log.debug(f"Metrics [{name}]: {duration_ms:.1f}ms")
    
    def get_stats(self, name: str) -> MetricsStats:
        """Get aggregated statistics for a metric."""
        with self._sample_lock:
            samples = self._samples.get(name, [])
            
        if not samples:
            return MetricsStats(name=name, count=0, total_ms=0, min_ms=0, max_ms=0, avg_ms=0)
        
        durations = [s.duration_ms for s in samples]
        return MetricsStats(
            name=name,
            count=len(durations),
            total_ms=sum(durations),
            min_ms=min(durations),
            max_ms=max(durations),
            avg_ms=sum(durations) / len(durations)
        )
    
    def get_all_stats(self) -> Dict[str, MetricsStats]:
        """Get statistics for all metrics."""
        with self._sample_lock:
            names = list(self._samples.keys())
        
        return {name: self.get_stats(name) for name in names}
    
    def clear(self):
        """Clear all metrics."""
        with self._sample_lock:
            self._samples.clear()
    
    def timed(self, name: str) -> Callable:
        """Decorator to time function execution."""
        def decorator(func: Callable) -> Callable:
            @functools.wraps(func)
            def wrapper(*args, **kwargs) -> Any:
                start = time.perf_counter()
                try:
                    return func(*args, **kwargs)
                finally:
                    duration_ms = (time.perf_counter() - start) * 1000
                    self.record(name, duration_ms)
            return wrapper
        return decorator
    
    def timed_async(self, name: str) -> Callable:
        """Decorator to time async function execution."""
        def decorator(func: Callable) -> Callable:
            @functools.wraps(func)
            async def wrapper(*args, **kwargs) -> Any:
                start = time.perf_counter()
                try:
                    return await func(*args, **kwargs)
                finally:
                    duration_ms = (time.perf_counter() - start) * 1000
                    self.record(name, duration_ms)
            return wrapper
        return decorator
    
    class timer:
        """Context manager for timing code blocks."""
        def __init__(self, metrics_instance: 'PerformanceMetrics', name: str):
            self.metrics = metrics_instance
            self.name = name
            self.start = None
        
        def __enter__(self):
            self.start = time.perf_counter()
            return self
        
        def __exit__(self, *args):
            duration_ms = (time.perf_counter() - self.start) * 1000
            self.metrics.record(self.name, duration_ms)


# Global singleton instance
metrics = PerformanceMetrics()


def print_metrics_report():
    """Print a formatted metrics report to console."""
    stats = metrics.get_all_stats()
    
    if not stats:
        print("No metrics collected yet.")
        return
    
    print("\n" + "=" * 60)
    print("PERFORMANCE METRICS REPORT")
    print("=" * 60)
    print(f"{'Metric':<30} {'Count':>8} {'Avg':>10} {'Min':>10} {'Max':>10}")
    print("-" * 60)
    
    for name, s in sorted(stats.items()):
        print(f"{name:<30} {s.count:>8} {s.avg_ms:>9.1f}ms {s.min_ms:>9.1f}ms {s.max_ms:>9.1f}ms")
    
    print("=" * 60)
    
    # Highlight any metrics over 500ms average
    slow = [s for s in stats.values() if s.avg_ms > 500]
    if slow:
        print("\n⚠️  BOTTLENECKS DETECTED (avg > 500ms):")
        for s in slow:
            print(f"   - {s.name}: {s.avg_ms:.1f}ms average")
    
    print()


# Convenience functions for common metrics
def time_whisper(duration_ms: float):
    metrics.record("whisper_transcribe", duration_ms)


def time_chat_generate(duration_ms: float):
    metrics.record("chat_generate", duration_ms)


def time_websocket_send(duration_ms: float):
    metrics.record("websocket_send", duration_ms)


def time_ffmpeg_export(duration_ms: float):
    metrics.record("ffmpeg_export", duration_ms)


def time_video_analyze(duration_ms: float):
    metrics.record("video_analyze", duration_ms)
