"""
God Mode Thumbnail Generator — layered AI-driven thumbnail creation.

Three-layer compositing pipeline:
  1. AI Background — generated via DALL-E 3 or Flux.1 from a visual prompt
  2. Face Cutout  — pre-captured expression PNG from the Face Bank
  3. Typography   — bold, high-contrast overlay text

Produces 3 variants for A/B testing with different expression + text combos.
Final output: 1280×720 JPEG with saturation/contrast polish.

Dependencies: Pillow (PIL), requests (for AI image API)
"""

from __future__ import annotations

import io
import json
import logging
import os
import random
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

THUMB_W, THUMB_H = 1280, 720
FACE_BANK_DIR = "assets/face_bank"

# Expression → face bank filename mapping
# User should populate assets/face_bank/ with PNGs named by expression
EXPRESSION_MAP = {
    "shocked": "shocked.png",
    "laughing": "laughing.png",
    "disgusted": "disgusted.png",
    "angry": "angry.png",
    "crying": "crying.png",
    "scared": "scared.png",
    "excited": "excited.png",
    "confused": "confused.png",
}

# Text styling
TEXT_COLORS = [
    ("#FFFF00", "#000000"),  # yellow text, black stroke
    ("#FFFFFF", "#FF0000"),  # white text, red stroke
    ("#00FF00", "#000000"),  # green text, black stroke
    ("#FF4444", "#FFFFFF"),  # red text, white stroke
]


# ---------------------------------------------------------------------------
# Background generation
# ---------------------------------------------------------------------------

def generate_ai_background(
    visual_prompt: str,
    api_token: Optional[str] = None,
    provider: str = "openai",
) -> Optional[bytes]:
    """Generate an AI background image from a text prompt.

    Args:
        visual_prompt: Scene description (no text, no faces)
        api_token: API key for the image generation service
        provider: 'openai' (DALL-E 3) or 'flux' (Flux.1 via fal.ai)

    Returns:
        Raw image bytes (PNG), or None on failure.
    """
    if not api_token:
        api_token = os.environ.get("OPENAI_API_KEY", "")
    if not api_token:
        log.warning("No image generation API key configured")
        return None

    full_prompt = (
        f"YouTube thumbnail background, cinematic, dramatic lighting, "
        f"vibrant saturated colors, no text, no people, no faces: {visual_prompt}"
    )

    try:
        if provider == "openai":
            return _generate_dalle3(full_prompt, api_token)
        else:
            log.warning("Unknown image provider: %s", provider)
            return None
    except Exception as e:
        log.error("AI background generation failed: %s", e)
        return None


def _generate_dalle3(prompt: str, api_key: str) -> Optional[bytes]:
    """Generate image via OpenAI DALL-E 3 API."""
    import requests

    resp = requests.post(
        "https://api.openai.com/v1/images/generations",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        json={
            "model": "dall-e-3",
            "prompt": prompt,
            "n": 1,
            "size": "1792x1024",
            "response_format": "b64_json",
        },
        timeout=60,
    )
    resp.raise_for_status()
    data = resp.json()
    import base64
    b64 = data["data"][0]["b64_json"]
    return base64.b64decode(b64)


# ---------------------------------------------------------------------------
# Face bank
# ---------------------------------------------------------------------------

def get_face_cutout(
    expression: str,
    workspace_path: str = "",
) -> Optional[bytes]:
    """Load a face cutout PNG from the face bank.

    Args:
        expression: Expression name (shocked, laughing, etc.)
        workspace_path: Base workspace path

    Returns:
        PNG bytes, or None if not found.
    """
    filename = EXPRESSION_MAP.get(expression.lower())
    if not filename:
        filename = f"{expression.lower()}.png"

    # Search in workspace face bank first, then project assets
    search_paths = []
    if workspace_path:
        search_paths.append(Path(workspace_path) / FACE_BANK_DIR / filename)
    search_paths.append(Path(__file__).resolve().parent.parent.parent / FACE_BANK_DIR / filename)

    for path in search_paths:
        if path.exists():
            log.info("Loaded face cutout: %s", path)
            return path.read_bytes()

    log.warning("Face cutout not found for expression '%s'", expression)
    return None


def list_available_expressions(workspace_path: str = "") -> List[str]:
    """List available face bank expressions."""
    expressions = []
    search_dirs = []
    if workspace_path:
        search_dirs.append(Path(workspace_path) / FACE_BANK_DIR)
    search_dirs.append(Path(__file__).resolve().parent.parent.parent / FACE_BANK_DIR)

    for d in search_dirs:
        if d.exists():
            for f in d.glob("*.png"):
                name = f.stem.lower()
                if name not in expressions:
                    expressions.append(name)

    return expressions


# ---------------------------------------------------------------------------
# Compositing
# ---------------------------------------------------------------------------

def composite_thumbnail(
    background: bytes,
    face: Optional[bytes],
    text: str,
    text_color: Tuple[str, str] = ("#FFFF00", "#000000"),
) -> bytes:
    """Compose a three-layer thumbnail.

    Args:
        background: Background image bytes (any format PIL can read)
        face: Face cutout PNG bytes (transparent background), or None
        text: Bold overlay text (ALL CAPS)
        text_color: (fill_color, stroke_color) hex strings

    Returns:
        Final JPEG thumbnail bytes (1280×720).
    """
    from PIL import Image, ImageDraw, ImageFont, ImageEnhance

    # Layer 1: Background — resize/crop to 1280×720
    bg = Image.open(io.BytesIO(background)).convert("RGBA")
    bg = _resize_cover(bg, THUMB_W, THUMB_H)

    # Layer 2: Face cutout — position on right side, bottom-aligned
    if face:
        try:
            face_img = Image.open(io.BytesIO(face)).convert("RGBA")
            # Scale face to ~60% of thumbnail height
            face_h = int(THUMB_H * 0.65)
            face_ratio = face_img.width / face_img.height
            face_w = int(face_h * face_ratio)
            face_img = face_img.resize((face_w, face_h), Image.LANCZOS)

            # Position: right side, bottom aligned
            x = THUMB_W - face_w - 20
            y = THUMB_H - face_h
            bg.paste(face_img, (x, y), face_img)
        except Exception as e:
            log.warning("Failed to composite face: %s", e)

    # Layer 3: Typography — bold text, upper-left area
    draw = ImageDraw.Draw(bg)
    font = _get_bold_font(text)
    fill_color, stroke_color = text_color

    # Position text in upper-left quadrant
    text_x, text_y = 40, 30
    draw.text(
        (text_x, text_y), text, font=font,
        fill=fill_color, stroke_width=6, stroke_fill=stroke_color,
    )

    # Polish: boost saturation + contrast
    rgb = bg.convert("RGB")
    rgb = ImageEnhance.Color(rgb).enhance(1.3)
    rgb = ImageEnhance.Contrast(rgb).enhance(1.15)

    # Export as JPEG
    buf = io.BytesIO()
    rgb.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


def _resize_cover(img, target_w: int, target_h: int):
    """Resize + center-crop to exactly fill target dimensions."""
    from PIL import Image

    src_ratio = img.width / img.height
    dst_ratio = target_w / target_h

    if src_ratio > dst_ratio:
        # Source is wider — fit height, crop width
        new_h = target_h
        new_w = int(target_h * src_ratio)
    else:
        # Source is taller — fit width, crop height
        new_w = target_w
        new_h = int(target_w / src_ratio)

    img = img.resize((new_w, new_h), Image.LANCZOS)

    # Center crop
    left = (new_w - target_w) // 2
    top = (new_h - target_h) // 2
    return img.crop((left, top, left + target_w, top + target_h))


def _get_bold_font(text: str, max_width: int = 600):
    """Get a bold font sized to fit the text within max_width."""
    from PIL import ImageFont

    # Try system fonts
    font_candidates = [
        "C:/Windows/Fonts/impact.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
        "/usr/share/fonts/truetype/msttcorefonts/Impact.ttf",
        "/System/Library/Fonts/Supplemental/Impact.ttf",
    ]

    font_path = None
    for fp in font_candidates:
        if Path(fp).exists():
            font_path = fp
            break

    # Binary search for optimal font size
    best_size = 40
    for size in range(120, 30, -4):
        try:
            if font_path:
                font = ImageFont.truetype(font_path, size)
            else:
                font = ImageFont.load_default()
            bbox = font.getbbox(text)
            text_w = bbox[2] - bbox[0]
            if text_w <= max_width:
                best_size = size
                break
        except Exception:
            continue

    try:
        if font_path:
            return ImageFont.truetype(font_path, best_size)
    except Exception:
        pass
    return ImageFont.load_default()


# ---------------------------------------------------------------------------
# Keyframe extraction
# ---------------------------------------------------------------------------

def extract_keyframe(video_path: str, timestamp: float = None) -> Optional[bytes]:
    """Extract a single high-quality frame from a video.

    If no timestamp given, picks a frame at 33% of duration (usually a
    high-energy moment after the intro).

    Returns JPEG bytes.
    """
    if timestamp is None:
        # Get duration and pick 33%
        try:
            probe = subprocess.run(
                ["ffprobe", "-v", "quiet", "-show_entries", "format=duration",
                 "-of", "csv=p=0", video_path],
                capture_output=True, text=True, timeout=10,
            )
            duration = float(probe.stdout.strip())
            timestamp = duration * 0.33
        except Exception:
            timestamp = 5.0  # fallback

    try:
        result = subprocess.run(
            ["ffmpeg", "-ss", str(timestamp), "-i", video_path,
             "-vframes", "1", "-f", "image2", "-vcodec", "mjpeg",
             "-q:v", "2", "pipe:1"],
            capture_output=True, timeout=15,
        )
        if result.returncode == 0 and len(result.stdout) > 1000:
            return result.stdout
    except Exception as e:
        log.error("Keyframe extraction failed: %s", e)

    return None


# ---------------------------------------------------------------------------
# High-level API
# ---------------------------------------------------------------------------

def generate_thumbnails(
    content_id: str,
    metadata: Dict[str, Any],
    video_path: str,
    workspace_path: str = "",
    num_variants: int = 3,
    api_token: Optional[str] = None,
) -> Dict[str, Any]:
    """Generate thumbnail variants for a content item.

    Uses metadata fields: thumbnail_visual_prompt, thumbnail_expression, thumbnail_text.
    Produces `num_variants` JPEG files saved to workspace thumbnails dir.

    Returns:
        {success, variants: [{path, expression, text, color}], ...}
    """
    visual_prompt = metadata.get("thumbnail_visual_prompt", "")
    expression = metadata.get("thumbnail_expression", "shocked")
    text = metadata.get("thumbnail_text", "")

    if not visual_prompt or not text:
        return {"success": False, "error": "Missing thumbnail_visual_prompt or thumbnail_text in metadata"}

    # Create output directory
    thumb_dir = Path(workspace_path) / "thumbnails" / content_id if workspace_path else Path("thumbnails") / content_id
    thumb_dir.mkdir(parents=True, exist_ok=True)

    # Step 1: Generate AI background
    bg_bytes = generate_ai_background(visual_prompt, api_token=api_token)

    # Fallback: extract keyframe if AI generation fails
    if not bg_bytes:
        log.info("AI background failed, falling back to keyframe extraction")
        bg_bytes = extract_keyframe(video_path)
    if not bg_bytes:
        return {"success": False, "error": "Could not generate background or extract keyframe"}

    # Step 2: Load face cutout
    face_bytes = get_face_cutout(expression, workspace_path)

    # Step 3: Generate variants with different color/text combos
    variants = []
    expressions_to_try = [expression]
    available = list_available_expressions(workspace_path)
    for alt in available:
        if alt != expression and len(expressions_to_try) < num_variants:
            expressions_to_try.append(alt)

    for i in range(num_variants):
        expr = expressions_to_try[i] if i < len(expressions_to_try) else expression
        face = get_face_cutout(expr, workspace_path) if expr != expression else face_bytes
        color = TEXT_COLORS[i % len(TEXT_COLORS)]

        try:
            thumb_bytes = composite_thumbnail(bg_bytes, face, text, color)
            variant_path = str(thumb_dir / f"variant_{i+1}.jpg")
            Path(variant_path).write_bytes(thumb_bytes)
            variants.append({
                "path": variant_path,
                "expression": expr,
                "text": text,
                "color": color[0],
            })
            log.info("Generated thumbnail variant %d: %s", i + 1, variant_path)
        except Exception as e:
            log.error("Thumbnail variant %d failed: %s", i + 1, e)

    if not variants:
        return {"success": False, "error": "All thumbnail variants failed"}

    return {
        "success": True,
        "content_id": content_id,
        "variants": variants,
        "thumbnail_dir": str(thumb_dir),
    }
