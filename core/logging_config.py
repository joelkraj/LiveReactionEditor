"""
Logging and observability for LiveReactionEditor.
Provides structured logging with configurable levels and timing utilities.
"""

from __future__ import annotations

import logging
import logging.config
import sys
import time
from contextlib import contextmanager
from typing import Optional, Dict, Any, Generator
from dataclasses import dataclass, field
from functools import wraps


# Default logging configuration
DEFAULT_LOG_CONFIG = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "standard": {
            "format": "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            "datefmt": "%Y-%m-%d %H:%M:%S"
        },
        "detailed": {
            "format": "%(asctime)s [%(levelname)s] %(name)s:%(lineno)d - %(message)s",
            "datefmt": "%Y-%m-%d %H:%M:%S"
        },
        "json": {
            "format": '{"time": "%(asctime)s", "level": "%(levelname)s", "logger": "%(name)s", "message": "%(message)s"}',
            "datefmt": "%Y-%m-%dT%H:%M:%S"
        }
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "level": "DEBUG",
            "formatter": "standard",
            "stream": "ext://sys.stdout"
        }
    },
    "loggers": {
        "core": {
            "level": "INFO",
            "handlers": ["console"],
            "propagate": False
        },
        "core.audio": {
            "level": "INFO",
            "handlers": ["console"],
            "propagate": False
        },
        "core.whisper": {
            "level": "INFO",
            "handlers": ["console"],
            "propagate": False
        },
        "core.chat": {
            "level": "INFO",
            "handlers": ["console"],
            "propagate": False
        },
        "core.video": {
            "level": "INFO",
            "handlers": ["console"],
            "propagate": False
        }
    },
    "root": {
        "level": "WARNING",
        "handlers": ["console"]
    }
}


def setup_logging(
    level: str = "INFO",
    format_type: str = "standard",
    module_levels: Optional[Dict[str, str]] = None
) -> None:
    """
    Setup logging for the application.
    
    Args:
        level: Default log level (DEBUG, INFO, WARNING, ERROR)
        format_type: Formatter to use (standard, detailed, json)
        module_levels: Optional per-module log levels
    """
    config = DEFAULT_LOG_CONFIG.copy()
    
    # Set console handler formatter
    if format_type in config["formatters"]:
        config["handlers"]["console"]["formatter"] = format_type
    
    # Set default level for core loggers
    for logger_name in ["core", "core.audio", "core.whisper", "core.chat", "core.video"]:
        if logger_name in config["loggers"]:
            config["loggers"][logger_name]["level"] = level
    
    # Apply per-module overrides
    if module_levels:
        for module, mod_level in module_levels.items():
            logger_key = f"core.{module}" if not module.startswith("core.") else module
            if logger_key in config["loggers"]:
                config["loggers"][logger_key]["level"] = mod_level
    
    logging.config.dictConfig(config)


def get_logger(name: str) -> logging.Logger:
    """
    Get a logger for a module.
    
    Args:
        name: Logger name (typically __name__)
        
    Returns:
        Configured logger instance
    """
    return logging.getLogger(name)


@dataclass
class Metrics:
    """
    Simple metrics collection for observability.
    
    Collects latency measurements and counter values.
    Thread-safe for basic operations.
    """
    counters: Dict[str, int] = field(default_factory=dict)
    timings: Dict[str, list] = field(default_factory=dict)
    
    def increment(self, name: str, value: int = 1) -> None:
        """Increment a counter."""
        self.counters[name] = self.counters.get(name, 0) + value
        
    def record_timing(self, name: str, duration_ms: float) -> None:
        """Record a timing measurement."""
        if name not in self.timings:
            self.timings[name] = []
        self.timings[name].append(duration_ms)
        
    def get_counter(self, name: str) -> int:
        """Get counter value."""
        return self.counters.get(name, 0)
    
    def get_timing_stats(self, name: str) -> Dict[str, float]:
        """Get timing statistics for a metric."""
        values = self.timings.get(name, [])
        if not values:
            return {"count": 0, "mean": 0, "min": 0, "max": 0}
        return {
            "count": len(values),
            "mean": sum(values) / len(values),
            "min": min(values),
            "max": max(values)
        }
    
    def clear(self) -> None:
        """Clear all metrics."""
        self.counters.clear()
        self.timings.clear()


# Global metrics instance
metrics = Metrics()


@contextmanager
def timed_operation(name: str, log_result: bool = True) -> Generator[None, None, None]:
    """
    Context manager for timing operations.
    
    Usage:
        with timed_operation("transcription"):
            result = transcriber.transcribe(audio)
            
    Args:
        name: Name of the operation
        log_result: Whether to log the duration
    """
    log = logging.getLogger("core.metrics")
    start = time.perf_counter()
    
    try:
        yield
    finally:
        elapsed_ms = (time.perf_counter() - start) * 1000
        metrics.record_timing(name, elapsed_ms)
        
        if log_result:
            log.debug(f"{name} took {elapsed_ms:.2f}ms")


def timed(name: Optional[str] = None):
    """
    Decorator for timing function execution.
    
    Usage:
        @timed("my_function")
        def my_function():
            ...
    """
    def decorator(func):
        op_name = name or func.__name__
        
        @wraps(func)
        def wrapper(*args, **kwargs):
            with timed_operation(op_name, log_result=True):
                return func(*args, **kwargs)
        return wrapper
    return decorator


# Initialize default logging on module import
setup_logging()
