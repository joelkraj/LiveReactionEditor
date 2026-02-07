"""
Error handling and recovery utilities for LiveReactionEditor.

Provides:
- Automatic retry with exponential backoff
- Audio device reconnection
- API timeout handling
- Graceful degradation support
- User-friendly error messages
"""

import asyncio
import logging
import functools
from typing import Callable, Any, Optional, TypeVar, List
from dataclasses import dataclass
import time

log = logging.getLogger(__name__)

T = TypeVar('T')


@dataclass
class RetryConfig:
    """Configuration for retry behavior."""
    max_attempts: int = 3
    base_delay_seconds: float = 1.0
    max_delay_seconds: float = 30.0
    exponential_base: float = 2.0
    
    # Exception types to retry on
    retryable_exceptions: tuple = (
        ConnectionError,
        TimeoutError,
        asyncio.TimeoutError,
    )


class RetryExhausted(Exception):
    """Raised when all retry attempts are exhausted."""
    def __init__(self, message: str, last_exception: Exception):
        super().__init__(message)
        self.last_exception = last_exception


def with_retry(config: Optional[RetryConfig] = None) -> Callable:
    """
    Decorator for automatic retry with exponential backoff.
    
    Usage:
        @with_retry()
        def flaky_function():
            ...
        
        @with_retry(RetryConfig(max_attempts=5))
        async def async_flaky_function():
            ...
    """
    cfg = config or RetryConfig()
    
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def sync_wrapper(*args, **kwargs) -> Any:
            last_exception = None
            
            for attempt in range(cfg.max_attempts):
                try:
                    return func(*args, **kwargs)
                except cfg.retryable_exceptions as e:
                    last_exception = e
                    delay = min(
                        cfg.base_delay_seconds * (cfg.exponential_base ** attempt),
                        cfg.max_delay_seconds
                    )
                    log.warning(
                        f"Retry {attempt + 1}/{cfg.max_attempts} for {func.__name__}: {e}. "
                        f"Waiting {delay:.1f}s..."
                    )
                    time.sleep(delay)
                except Exception as e:
                    # Non-retryable exception
                    raise
            
            raise RetryExhausted(
                f"All {cfg.max_attempts} attempts failed for {func.__name__}",
                last_exception
            )
        
        @functools.wraps(func)
        async def async_wrapper(*args, **kwargs) -> Any:
            last_exception = None
            
            for attempt in range(cfg.max_attempts):
                try:
                    return await func(*args, **kwargs)
                except cfg.retryable_exceptions as e:
                    last_exception = e
                    delay = min(
                        cfg.base_delay_seconds * (cfg.exponential_base ** attempt),
                        cfg.max_delay_seconds
                    )
                    log.warning(
                        f"Retry {attempt + 1}/{cfg.max_attempts} for {func.__name__}: {e}. "
                        f"Waiting {delay:.1f}s..."
                    )
                    await asyncio.sleep(delay)
                except Exception as e:
                    # Non-retryable exception
                    raise
            
            raise RetryExhausted(
                f"All {cfg.max_attempts} attempts failed for {func.__name__}",
                last_exception
            )
        
        # Return appropriate wrapper based on function type
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        return sync_wrapper
    
    return decorator


class AudioDeviceMonitor:
    """
    Monitor for audio device disconnection and reconnection.
    
    Usage:
        monitor = AudioDeviceMonitor()
        monitor.on_disconnect = lambda device: print(f"Lost: {device}")
        monitor.on_reconnect = lambda device: print(f"Found: {device}")
        
        await monitor.start()
    """
    
    def __init__(self, check_interval: float = 2.0):
        self.check_interval = check_interval
        self._running = False
        self._known_devices: set = set()
        
        self.on_disconnect: Optional[Callable[[str], None]] = None
        self.on_reconnect: Optional[Callable[[str], None]] = None
    
    async def start(self):
        """Start monitoring for device changes."""
        self._running = True
        self._known_devices = set(self._get_devices())
        
        while self._running:
            await asyncio.sleep(self.check_interval)
            current = set(self._get_devices())
            
            # Check for disconnections
            disconnected = self._known_devices - current
            for device in disconnected:
                log.warning(f"Audio device disconnected: {device}")
                if self.on_disconnect:
                    self.on_disconnect(device)
            
            # Check for reconnections
            reconnected = current - self._known_devices
            for device in reconnected:
                log.info(f"Audio device reconnected: {device}")
                if self.on_reconnect:
                    self.on_reconnect(device)
            
            self._known_devices = current
    
    def stop(self):
        """Stop monitoring."""
        self._running = False
    
    def _get_devices(self) -> List[str]:
        """Get list of audio devices. Platform-specific."""
        try:
            import sounddevice as sd
            devices = sd.query_devices()
            return [d['name'] for d in devices if d['max_input_channels'] > 0]
        except Exception as e:
            log.debug(f"Could not query audio devices: {e}")
            return []


class GracefulDegradation:
    """
    Manages graceful degradation when components fail.
    
    Usage:
        degradation = GracefulDegradation()
        
        if not degradation.is_available("whisper"):
            # Use fallback transcription
        
        degradation.mark_failed("whisper", "Model failed to load")
        degradation.mark_recovered("whisper")
    """
    
    def __init__(self):
        self._failed_components: dict = {}
    
    def mark_failed(self, component: str, reason: str):
        """Mark a component as failed."""
        self._failed_components[component] = {
            "reason": reason,
            "timestamp": time.time()
        }
        log.error(f"Component '{component}' failed: {reason}")
    
    def mark_recovered(self, component: str):
        """Mark a component as recovered."""
        if component in self._failed_components:
            del self._failed_components[component]
            log.info(f"Component '{component}' recovered")
    
    def is_available(self, component: str) -> bool:
        """Check if a component is available."""
        return component not in self._failed_components
    
    def get_status(self) -> dict:
        """Get status of all components."""
        return {
            "failed": self._failed_components,
            "degraded": len(self._failed_components) > 0
        }


# User-friendly error messages
ERROR_MESSAGES = {
    "audio_device_lost": "🎤 Audio device disconnected. Please check your microphone connection.",
    "api_timeout": "🌐 API request timed out. Retrying...",
    "api_rate_limit": "⏱️ API rate limit reached. Waiting before retry.",
    "ffmpeg_failed": "🎬 Video export failed. Please check FFmpeg installation.",
    "websocket_disconnected": "📡 Chat overlay disconnected. Reconnecting...",
    "whisper_failed": "🗣️ Transcription error. Audio may not be analyzed.",
    "model_load_failed": "📥 Failed to load AI model. Please check your configuration.",
}


def get_user_message(error_key: str) -> str:
    """Get user-friendly error message."""
    return ERROR_MESSAGES.get(error_key, "An unexpected error occurred.")


# Global instances
degradation = GracefulDegradation()
