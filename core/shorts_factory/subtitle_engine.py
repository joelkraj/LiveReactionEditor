"""
Dynamic subtitle engine for Shorts Factory.

Generates .ASS subtitle files with per-word positioning that sits
just above the webcam region.  Stanimus-style captions:
  - Komika Axis / The Bold Font
  - Massive black outline, no shadow
  - Elastic pop: 120% → 100% over 150ms
  - Impact-word coloring (cyan at 110% scale)
"""

from __future__ import annotations

import logging
import os
import tempfile
from typing import Dict, List, Any, Optional, Set

log = logging.getLogger(__name__)

# Layout constants — import from compositor to stay in sync
OUT_W = 1080
OUT_H = 1920
try:
    from .compositor import DESKTOP_H, WEBCAM_H
except Exception:
    DESKTOP_H = 1270
    WEBCAM_H  = 650

# Style defaults — Stanimus look
DEFAULT_FONT_SIZE = 80
DEFAULT_FONT_NAME = "Komika Axis"
DEFAULT_PRIMARY_COLOR = "&H00FFFFFF"   # White (ASS BGR)
DEFAULT_OUTLINE_COLOR = "&H00000000"   # Black
DEFAULT_OUTLINE_WIDTH = 4.5
DEFAULT_SHADOW = 3                     # Drop shadow for depth/pop

# Animation: elastic pop
POP_START_SCALE = 120     # Start at 120%
POP_END_SCALE = 100       # Settle to 100%
POP_DURATION_MS = 150     # Animation duration in ms

# Impact-word coloring
IMPACT_COLOR = "&H00FFFF00"   # Cyan in ASS BGR
IMPACT_SCALE = 110            # Impact words stay at 110%
IMPACT_WORDS: Set[str] = {
    # Exclamations & reactions
    "dead", "crazy", "insane", "fire", "sick", "wild", "nuts",
    "clutch", "legendary", "what", "no", "oh", "yo", "dude",
    "bruh", "omg", "bro", "god", "damn", "bruh",
    # Emphasis / hype
    "huge", "money", "kill", "win", "lost", "lose", "won",
    "actually", "literally", "never", "ever", "always",
    "really", "seriously", "honestly", "obviously",
    # Emotion
    "love", "hate", "scared", "funny", "hilarious", "amazing",
    "terrible", "horrible", "beautiful", "disgusting", "perfect",
    "worst", "best", "favorite", "stupid", "smart", "wrong",
    "right", "true", "real", "fake", "bad", "good", "great",
    # Common filler that adds energy when colored
    "like", "just", "wait", "look", "stop", "think", "know",
    "why", "how", "who", "when", "where", "this", "that",
    "here", "there", "man", "guy", "girl", "people", "thing",
    # Action / drama
    "fight", "hit", "run", "die", "died", "live", "broke",
    "caught", "got", "get", "take", "make", "said", "told",
    "saw", "see", "hear", "feel", "want", "need", "try",
    # Sports
    "nba", "nfl", "ufc", "mma", "mlb", "nhl",
    "basketball", "football", "soccer", "boxing", "baseball",
    "hockey", "tennis", "golf", "wrestling",
    "lebron", "curry", "jordan", "messi", "ronaldo",
    "kobe", "brady", "mahomes", "tyson", "mcgregor",
    "dunk", "slam", "knockout", "goal", "touchdown",
    "score", "scored", "points", "game", "match", "round",
    "champion", "championship", "finals", "playoff", "playoffs",
    "team", "player", "goat", "mvp", "ring", "rings",
}


def _is_impact(word: str) -> bool:
    """Check if a word should get impact coloring.

    Matches against IMPACT_WORDS set, plus any word that is/contains
    a number (e.g. '100', '3x', '50%') or a percentage sign.
    """
    cleaned = word.strip().lower().rstrip(".,!?'\"")
    if cleaned in IMPACT_WORDS:
        return True
    # Numbers, percentages, dollar amounts
    stripped = cleaned.lstrip("$").rstrip("%")
    if any(ch.isdigit() for ch in stripped):
        return True
    if "%" in word or "$" in word:
        return True
    return False


def _format_ass_time(seconds: float) -> str:
    """Format seconds as ASS timestamp: H:MM:SS.CC (centiseconds)."""
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = seconds % 60
    cs = int((s - int(s)) * 100)
    return f"{h}:{m:02d}:{int(s):02d}.{cs:02d}"


def _build_ass_header(
    font_name: str = DEFAULT_FONT_NAME,
    font_size: int = DEFAULT_FONT_SIZE,
    primary_color: str = DEFAULT_PRIMARY_COLOR,
    outline_color: str = DEFAULT_OUTLINE_COLOR,
    outline_width: float = DEFAULT_OUTLINE_WIDTH,
    shadow: int = DEFAULT_SHADOW,
) -> str:
    """Build the .ASS file header with script info and style definition."""
    return f"""[Script Info]
Title: Shorts Factory Captions
ScriptType: v4.00+
PlayResX: {OUT_W}
PlayResY: {OUT_H}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font_name},{font_size},{primary_color},&H000000FF,{outline_color},&H80000000,-1,0,0,0,100,100,0,0,1,{outline_width},{shadow},2,10,10,10,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def generate_ass_subtitles(
    words: List[Dict[str, Any]],
    font_name: str = DEFAULT_FONT_NAME,
    font_size: int = DEFAULT_FONT_SIZE,
    webcam_height: int = WEBCAM_H,
) -> str:
    """
    Generate .ASS subtitle content with Stanimus-style captions.

    Static webcam positioning:
      Y = OUT_H - webcam_height - CAPTION_PADDING

    Per-word:
      - Normal words: white, elastic pop 120% → 100% over 150ms
      - Impact words: cyan, pop 120% → 110% (stays slightly bigger)

    Args:
        words: List of {word, start, end} from transcriber.
        font_name: Font for captions.
        font_size: Font size.
        webcam_height: Static webcam height in pixels.

    Returns:
        Complete .ASS file content as string.
    """
    header = _build_ass_header(font_name=font_name, font_size=font_size)

    # Fixed Y position — sit right on the desktop/webcam border
    pos_y = DESKTOP_H + 10
    pos_y = max(font_size + 20, min(pos_y, OUT_H - 200))
    pos_x = OUT_W // 2

    lines: List[str] = []

    for w in words:
        text = w["word"]
        start_sec = w["start"]
        end_sec = w["end"]

        if not text or end_sec <= start_sec:
            continue

        t_start = _format_ass_time(start_sec)
        t_end = _format_ass_time(end_sec)

        # Check if this is an impact word (set match + numbers/percentages)
        is_impact = _is_impact(text)

        if is_impact:
            # Impact word: cyan, pop 120% → 110%
            override = (
                f"{{\\an2\\pos({pos_x},{pos_y})"
                f"\\c{IMPACT_COLOR}"
                f"\\fscx{POP_START_SCALE}\\fscy{POP_START_SCALE}"
                f"\\t(0,{POP_DURATION_MS},\\fscx{IMPACT_SCALE}\\fscy{IMPACT_SCALE})}}"
            )
        else:
            # Normal word: white, pop 120% → 100%
            override = (
                f"{{\\an2\\pos({pos_x},{pos_y})"
                f"\\fscx{POP_START_SCALE}\\fscy{POP_START_SCALE}"
                f"\\t(0,{POP_DURATION_MS},\\fscx{POP_END_SCALE}\\fscy{POP_END_SCALE})}}"
            )

        line = f"Dialogue: 0,{t_start},{t_end},Default,,0,0,0,,{override}{text}"
        lines.append(line)

    impact_count = sum(1 for w in words if _is_impact(w["word"]))
    log.info("Generated %d subtitle lines (%d impact words)", len(lines), impact_count)
    return header + "\n".join(lines) + "\n"


def write_ass_file(
    ass_content: str,
    output_path: Optional[str] = None,
) -> str:
    """
    Write .ASS content to a file. If no output_path given, creates a temp file.

    Returns the path to the written file.
    """
    if output_path is None:
        fd, output_path = tempfile.mkstemp(suffix=".ass")
        os.close(fd)

    with open(output_path, "w", encoding="utf-8-sig") as f:
        f.write(ass_content)

    log.info("Wrote .ASS subtitle file: %s", output_path)
    return output_path
