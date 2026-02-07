"""
YouTube metadata and transcript parsing.
Fetches video metadata using yt-dlp and parses user-provided transcripts.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import List, Optional
import json

log = logging.getLogger(__name__)


@dataclass
class VideoMetadata:
    """Metadata for a YouTube video."""
    title: str
    description: str
    channel: str
    duration: float  # Seconds
    url: str
    thumbnail_url: str = ""
    upload_date: str = ""
    view_count: int = 0
    
    def to_dict(self):
        return {
            "title": self.title,
            "description": self.description,
            "channel": self.channel,
            "duration": self.duration,
            "url": self.url,
            "thumbnail_url": self.thumbnail_url,
            "upload_date": self.upload_date,
            "view_count": self.view_count
        }


@dataclass
class TranscriptLine:
    """A single line of transcript with timestamp."""
    text: str
    start_time: float
    end_time: float


def fetch_metadata(url: str) -> Optional[VideoMetadata]:
    """
    Fetch video metadata from YouTube URL.
    
    Uses yt-dlp library for metadata extraction.
    No API key required.
    
    Args:
        url: YouTube video URL
        
    Returns:
        VideoMetadata or None if fetch failed
    """
    try:
        import yt_dlp
        
        ydl_opts = {
            'quiet': True,
            'no_warnings': True,
            'extract_flat': False,
            'skip_download': True,
        }
        
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            
        if info is None:
            return None
            
        return VideoMetadata(
            title=info.get('title', ''),
            description=info.get('description', ''),
            channel=info.get('uploader', info.get('channel', '')),
            duration=float(info.get('duration', 0)),
            url=url,
            thumbnail_url=info.get('thumbnail', ''),
            upload_date=info.get('upload_date', ''),
            view_count=int(info.get('view_count', 0))
        )
        
    except ImportError:
        log.error("yt-dlp not installed. Run: pip install yt-dlp")
        return None
    except Exception as e:
        log.error(f"Failed to fetch metadata: {e}")
        return None


def parse_transcript(text: str) -> List[TranscriptLine]:
    """
    Parse a user-pasted transcript into structured lines.
    
    Supports common formats:
    - "0:00 Text here" (timestamp at start)
    - "[00:00:00] Text here" (bracketed timestamp)
    - "00:00:00.000 --> 00:00:02.000\nText here" (SRT format)
    
    Args:
        text: Raw transcript text
        
    Returns:
        List of TranscriptLine objects
    """
    lines = []
    
    # Try different parsers
    parsed = _parse_youtube_format(text)
    if parsed:
        return parsed
        
    parsed = _parse_srt_format(text)
    if parsed:
        return parsed
        
    parsed = _parse_bracketed_format(text)
    if parsed:
        return parsed
        
    # Fallback: treat entire text as single line
    if text.strip():
        lines.append(TranscriptLine(
            text=text.strip(),
            start_time=0.0,
            end_time=0.0
        ))
        
    return lines


def _parse_youtube_format(text: str) -> List[TranscriptLine]:
    """
    Parse YouTube transcript format.
    Example: "0:00 Hello\n0:05 World"
    """
    pattern = r'^(\d+:?\d*:\d{2})\s+(.+)$'
    lines = []
    
    for line in text.strip().split('\n'):
        match = re.match(pattern, line.strip())
        if match:
            timestamp, content = match.groups()
            seconds = _parse_timestamp(timestamp)
            lines.append(TranscriptLine(
                text=content.strip(),
                start_time=seconds,
                end_time=seconds + 5.0  # Estimate
            ))
            
    return lines


def _parse_srt_format(text: str) -> List[TranscriptLine]:
    """
    Parse SRT subtitle format.
    """
    pattern = r'(\d{2}:\d{2}:\d{2}[,\.]\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2}[,\.]\d{3})'
    lines = []
    
    blocks = re.split(r'\n\n+', text.strip())
    
    for block in blocks:
        block_lines = block.strip().split('\n')
        if len(block_lines) >= 2:
            for line in block_lines:
                match = re.match(pattern, line)
                if match:
                    start = _parse_srt_timestamp(match.group(1))
                    end = _parse_srt_timestamp(match.group(2))
                    # Get text from remaining lines
                    text_lines = [l for l in block_lines if not re.match(r'^\d+$', l) and '-->' not in l]
                    if text_lines:
                        lines.append(TranscriptLine(
                            text=' '.join(text_lines),
                            start_time=start,
                            end_time=end
                        ))
                    break
                    
    return lines


def _parse_bracketed_format(text: str) -> List[TranscriptLine]:
    """
    Parse bracketed timestamp format.
    Example: "[00:00:00] Hello"
    """
    pattern = r'\[(\d{1,2}:\d{2}(?::\d{2})?)\]\s*(.+)'
    lines = []
    
    for line in text.strip().split('\n'):
        match = re.match(pattern, line.strip())
        if match:
            timestamp, content = match.groups()
            seconds = _parse_timestamp(timestamp)
            lines.append(TranscriptLine(
                text=content.strip(),
                start_time=seconds,
                end_time=seconds + 5.0
            ))
            
    return lines


def _parse_timestamp(ts: str) -> float:
    """Parse timestamp string to seconds."""
    parts = ts.replace(',', '.').split(':')
    
    if len(parts) == 2:
        minutes, seconds = parts
        return int(minutes) * 60 + float(seconds)
    elif len(parts) == 3:
        hours, minutes, seconds = parts
        return int(hours) * 3600 + int(minutes) * 60 + float(seconds)
    else:
        return 0.0


def _parse_srt_timestamp(ts: str) -> float:
    """Parse SRT timestamp (00:00:00,000) to seconds."""
    ts = ts.replace(',', '.')
    parts = ts.split(':')
    if len(parts) == 3:
        hours, minutes, seconds = parts
        return int(hours) * 3600 + int(minutes) * 60 + float(seconds)
    return 0.0
