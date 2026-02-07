"""
Tests for YouTube metadata and transcript parsing.
"""

import pytest
from core.context.youtube import (
    VideoMetadata, TranscriptLine,
    parse_transcript, _parse_timestamp
)


class TestVideoMetadata:
    """Tests for VideoMetadata dataclass."""
    
    def test_create_metadata(self):
        """Test creating metadata."""
        meta = VideoMetadata(
            title="Test Video",
            description="A test description",
            channel="TestChannel",
            duration=300.0,
            url="https://youtube.com/watch?v=test"
        )
        
        assert meta.title == "Test Video"
        assert meta.duration == 300.0
        
    def test_to_dict(self):
        """Test metadata serialization."""
        meta = VideoMetadata(
            title="Test", description="", channel="Ch",
            duration=60.0, url="url"
        )
        
        d = meta.to_dict()
        assert "title" in d
        assert "duration" in d


class TestParseTranscript:
    """Tests for transcript parsing."""
    
    def test_parse_youtube_format(self):
        """Test parsing YouTube format."""
        text = """0:00 Hello everyone
0:05 Welcome to the video
0:10 Let's get started"""
        
        lines = parse_transcript(text)
        
        assert len(lines) == 3
        assert lines[0].text == "Hello everyone"
        assert lines[0].start_time == 0.0
        assert lines[1].start_time == 5.0
        
    def test_parse_bracketed_format(self):
        """Test parsing bracketed format."""
        text = """[0:00] Hello
[0:30] World"""
        
        lines = parse_transcript(text)
        
        assert len(lines) == 2
        assert lines[0].text == "Hello"
        assert lines[1].start_time == 30.0
        
    def test_parse_empty(self):
        """Test parsing empty string."""
        lines = parse_transcript("")
        assert len(lines) == 0
        
    def test_parse_plain_text(self):
        """Test parsing plain text without timestamps."""
        text = "Just some plain text without timestamps"
        
        lines = parse_transcript(text)
        
        # Should fall back to single line
        assert len(lines) == 1
        assert lines[0].start_time == 0.0


class TestParseTimestamp:
    """Tests for timestamp parsing."""
    
    def test_parse_mm_ss(self):
        """Test parsing mm:ss format."""
        assert _parse_timestamp("1:30") == 90.0
        
    def test_parse_hh_mm_ss(self):
        """Test parsing hh:mm:ss format."""
        assert _parse_timestamp("1:30:00") == 5400.0
        
    def test_parse_zero(self):
        """Test parsing zero timestamp."""
        assert _parse_timestamp("0:00") == 0.0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
