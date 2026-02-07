"""
Tests for logging and observability module.
"""

import pytest
import logging
import io
import json
from unittest.mock import patch
from core.logging import setup_logging, get_logger, Metrics, timed_operation, timed, metrics


class TestLoggingSetup:
    """Tests for logging configuration."""
    
    def test_setup_logging_standard(self):
        """Test standard logging setup."""
        setup_logging(level="DEBUG", format_type="standard")
        logger = get_logger("core.test")
        assert logger.getEffectiveLevel() == logging.DEBUG  # Should match level passed to setup_logging
        
    def test_get_logger(self):
        """Test getting a logger."""
        logger = get_logger("test_logger")
        assert isinstance(logger, logging.Logger)
        assert logger.name == "test_logger"


class TestMetrics:
    """Tests for Metrics collection."""
    
    def test_metrics_increment(self):
        """Test counter increment."""
        m = Metrics()
        m.increment("test_counter")
        assert m.get_counter("test_counter") == 1
        m.increment("test_counter", 5)
        assert m.get_counter("test_counter") == 6
        
    def test_metrics_timing(self):
        """Test timing recording."""
        m = Metrics()
        m.record_timing("test_op", 100.5)
        m.record_timing("test_op", 200.5)
        
        stats = m.get_timing_stats("test_op")
        assert stats["count"] == 2
        assert stats["mean"] == 150.5
        assert stats["min"] == 100.5
        assert stats["max"] == 200.5
        
    def test_metrics_clear(self):
        """Test clearing metrics."""
        m = Metrics()
        m.increment("c")
        m.record_timing("t", 10)
        m.clear()
        assert m.get_counter("c") == 0
        assert m.get_timing_stats("t")["count"] == 0


class TestTimingUtilities:
    """Tests for timing context managers and decorators."""
    
    def test_timed_operation(self):
        """Test timed_operation context manager."""
        metrics.clear()
        with timed_operation("context_op", log_result=False):
            pass
            
        stats = metrics.get_timing_stats("context_op")
        assert stats["count"] == 1
        assert stats["mean"] > 0
        
    def test_timed_decorator(self):
        """Test timed decorator."""
        metrics.clear()
        
        @timed("decorated_op")
        def sample_func():
            return "done"
            
        result = sample_func()
        assert result == "done"
        
        stats = metrics.get_timing_stats("decorated_op")
        assert stats["count"] == 1


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
