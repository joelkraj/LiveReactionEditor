"""
BodaAIClient — Unified AI client with Gemini-first, OpenRouter-fallback architecture.

Model routing is centralized in core.config (AiModelsConfig / AiFallbackModelsConfig).
This module reads those settings at init time so upgrading models is a one-file change.

Uses google-genai SDK for Gemini Direct, httpx for OpenRouter fallback.
"""

from __future__ import annotations

import base64
import json
import logging
import os
import time
import uuid
from datetime import datetime, timezone
from typing import Any, AsyncIterator, Dict, List, Optional, Tuple, Type

from google import genai
from google.genai import types
from google.genai.errors import APIError as GeminiAPIError

import httpx

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Centralized model routing — built from core.config
# ---------------------------------------------------------------------------

def _load_model_tables():
    """Build TASK_MODELS, IMAGE_MODEL, and COST_PER_1M from core.config."""
    try:
        from core.config import load_config
        cfg = load_config()
        m = cfg.ai.models
        fb = cfg.ai.fallback_models
    except Exception:
        # Fallback defaults if config can't load
        log.warning("Could not load config — using hardcoded model defaults")
        from types import SimpleNamespace
        m = SimpleNamespace(
            strategy="gemini-3-pro-preview",
            multimodal="gemini-3-flash-preview",
            routine="gemini-2.5-flash-lite",
            image_gen="gemini-2.5-flash-image",
        )
        fb = SimpleNamespace(
            strategy="anthropic/claude-3-7-sonnet",
            multimodal="anthropic/claude-3-5-sonnet",
            routine="google/gemini-2.5-flash-lite",
        )

    task_models = {
        "strategy":   (m.strategy,   fb.strategy),
        "multimodal": (m.multimodal, fb.multimodal),
        "routine":    (m.routine,    fb.routine),
    }
    image_model = m.image_gen
    return task_models, image_model


TASK_MODELS, IMAGE_MODEL = _load_model_tables()

# Thinking levels per task
THINKING_LEVELS: Dict[str, Optional[str]] = {
    "strategy":  "HIGH",
    "multimodal": "LOW",
    "routine":   None,  # budget=0 → thinking off
}

# Cost per 1M tokens (USD) for usage estimation
# These are best-effort estimates; add new models as they are released.
COST_PER_1M: Dict[str, Tuple[float, float]] = {
    # Gemini Direct
    "gemini-3-pro-preview":   (1.25, 10.00),
    "gemini-3-flash-preview": (0.15, 0.60),
    "gemini-2.5-flash-lite":  (0.075, 0.30),
    "gemini-2.5-flash":       (0.10, 0.40),
    "gemini-2.5-flash-image": (0.10, 0.40),
    # OpenRouter fallbacks
    "anthropic/claude-3-7-sonnet": (3.00, 15.00),
    "anthropic/claude-3-5-sonnet": (3.00, 15.00),
    "google/gemini-2.5-flash-lite": (0.075, 0.30),
}

# Error codes that trigger fallback
FALLBACK_CODES = {429, 500, 503}


def get_models() -> Dict[str, str]:
    """Return a flat dict of task→primary_model for downstream files to reference.

    Example: get_models()["strategy"] → "gemini-3-pro-preview"
    """
    return {task: primary for task, (primary, _) in TASK_MODELS.items()}

OPENROUTER_BASE = "https://openrouter.ai/api/v1"

# Google Search grounding trigger keywords
GROUNDING_KEYWORDS = {
    "trend", "trends", "trending", "current", "latest", "competitors",
    "scout", "scouting", "daily scout", "viral", "what's popular",
}


# ---------------------------------------------------------------------------
# BodaAIClient
# ---------------------------------------------------------------------------

class BodaAIClient:
    """Gemini-first, OpenRouter-fallback AI client."""

    def __init__(
        self,
        gemini_key: Optional[str] = None,
        openrouter_key: Optional[str] = None,
        db_path: Optional[str] = None,
    ):
        gk = gemini_key or os.environ.get("GEMINI_API_KEY", "")
        self._gemini = genai.Client(api_key=gk) if gk else None
        self._or_key = openrouter_key or os.environ.get(
            "OPENROUTER_API_KEY", os.environ.get("LRE_API__TOKEN", "")
        )
        self._db_path = db_path
        if not self._gemini:
            log.warning("No GEMINI_API_KEY — Gemini Direct disabled, OpenRouter only")
        if not self._or_key:
            log.warning("No OPENROUTER_API_KEY — fallback disabled")

    # ------------------------------------------------------------------
    # Public: synchronous chat (text + multimodal)
    # ------------------------------------------------------------------

    def chat(
        self,
        *,
        task: str,
        prompt: str,
        system: Optional[str] = None,
        images: Optional[List[str]] = None,
        audio: Optional[List[Tuple[str, str]]] = None,
        max_tokens: int = 500,
        temperature: float = 0.3,
        caller: Optional[str] = None,
        response_schema: Optional[Type] = None,
        enable_grounding: Optional[bool] = None,
    ) -> Optional[str]:
        """Synchronous text/multimodal call with Gemini → OpenRouter fallback.

        Args:
            task: 'strategy', 'multimodal', or 'routine'
            prompt: Text prompt
            system: Optional system instruction
            images: Optional list of base64-encoded JPEG strings
            audio: Optional list of (base64_data, format) tuples
            max_tokens: Max output tokens
            temperature: Sampling temperature
            caller: Label for usage logging (e.g. 'classifier')
            response_schema: Optional Pydantic model for structured output
            enable_grounding: Force Google Search grounding on/off.
                              None = auto (on for strategy if keywords match)

        Returns:
            Response text, or None on total failure.
        """
        primary, fallback = TASK_MODELS.get(task, TASK_MODELS["multimodal"])

        # --- Try Gemini Direct ---
        if self._gemini:
            t0 = time.monotonic()
            try:
                parts = self._build_gemini_parts(prompt, images, audio)
                config = self._build_gemini_config(
                    task, system, max_tokens, temperature,
                    response_schema, enable_grounding, prompt,
                )
                resp = self._gemini.models.generate_content(
                    model=primary, contents=parts, config=config,
                )
                latency = int((time.monotonic() - t0) * 1000)
                text = self._extract_text(resp)
                self._log_usage(
                    provider="gemini", model=primary, task=task,
                    tokens_in=getattr(resp.usage_metadata, "prompt_token_count", 0) if resp.usage_metadata else 0,
                    tokens_out=getattr(resp.usage_metadata, "candidates_token_count", 0) if resp.usage_metadata else 0,
                    latency_ms=latency, success=True, caller=caller,
                )
                return text

            except GeminiAPIError as e:
                code = getattr(e, "code", 0) or 0
                if code in FALLBACK_CODES:
                    log.warning("Gemini %d on %s, falling back to OpenRouter", code, primary)
                    self._log_system("warning", "gemini_fallback",
                                     f"Gemini {code} on {primary}: {e}")
                else:
                    log.error("Gemini non-retriable error %d: %s", code, e)
                    self._log_system("error", "gemini_error",
                                     f"Gemini {code} on {primary}: {e}")
                    return None

            except Exception as e:
                log.error("Gemini unexpected error: %s", e)
                self._log_system("error", "gemini_error", str(e))

        # --- Fallback: OpenRouter ---
        if not self._or_key:
            log.error("No OpenRouter key for fallback")
            return None

        return self._openrouter_chat(
            model=fallback, prompt=prompt, system=system,
            images=images, audio=audio, max_tokens=max_tokens,
            temperature=temperature, task=task, caller=caller,
        )

    # ------------------------------------------------------------------
    # Public: async streaming chat (for live chat overlay)
    # ------------------------------------------------------------------

    async def chat_stream(
        self,
        *,
        task: str,
        prompt: str,
        system: Optional[str] = None,
        max_tokens: int = 150,
        temperature: float = 0.7,
    ) -> AsyncIterator[str]:
        """Async streaming for live chat generation.

        Yields text chunks as they arrive from Gemini.
        Falls back to OpenRouter non-streaming if Gemini fails.
        """
        primary, fallback = TASK_MODELS.get(task, TASK_MODELS["routine"])

        if self._gemini:
            try:
                parts = [types.Part.from_text(text=prompt)]
                config = self._build_gemini_config(
                    task, system, max_tokens, temperature,
                )
                async for chunk in await self._gemini.aio.models.generate_content_stream(
                    model=primary, contents=parts, config=config,
                ):
                    if chunk.text:
                        yield chunk.text
                return
            except GeminiAPIError as e:
                code = getattr(e, "code", 0) or 0
                if code in FALLBACK_CODES:
                    log.warning("Gemini stream %d, falling back", code)
                else:
                    log.error("Gemini stream error %d: %s", code, e)
                    return
            except Exception as e:
                log.error("Gemini stream unexpected: %s", e)

        # Fallback: non-streaming OpenRouter call, yield entire response
        text = self._openrouter_chat(
            model=fallback, prompt=prompt, system=system,
            max_tokens=max_tokens, temperature=temperature,
            task=task,
        )
        if text:
            yield text

    # ------------------------------------------------------------------
    # Public: image generation (Nano Banana)
    # ------------------------------------------------------------------

    def generate_image(
        self,
        prompt: str,
        aspect_ratio: str = "16:9",
    ) -> Optional[bytes]:
        """Generate an image via Nano Banana (gemini-2.5-flash-image).

        Returns raw image bytes (PNG/JPEG) or None on failure.
        """
        if not self._gemini:
            log.warning("No Gemini client for image generation")
            return None

        full_prompt = (
            "YouTube thumbnail background, cinematic, dramatic lighting, "
            f"vibrant saturated colors, no text, no people, no faces: {prompt}"
        )

        try:
            resp = self._gemini.models.generate_content(
                model=IMAGE_MODEL,
                contents=full_prompt,
                config=types.GenerateContentConfig(
                    image_config=types.ImageConfig(aspect_ratio=aspect_ratio),
                ),
            )
            for part in resp.parts:
                if part.inline_data is not None:
                    img = part.as_image()
                    # Convert PIL Image to bytes
                    import io
                    buf = io.BytesIO()
                    img.save(buf, format="PNG")
                    self._log_usage(
                        provider="gemini", model=IMAGE_MODEL, task="image_gen",
                        tokens_in=0, tokens_out=0, latency_ms=0,
                        success=True, caller="thumbnail",
                    )
                    return buf.getvalue()

            log.warning("Nano Banana returned no image parts")
            return None

        except Exception as e:
            log.error("Image generation failed: %s", e)
            self._log_system("error", "image_gen", str(e))
            return None

    # ------------------------------------------------------------------
    # Internal: Gemini helpers
    # ------------------------------------------------------------------

    def _build_gemini_parts(
        self,
        prompt: str,
        images: Optional[List[str]] = None,
        audio: Optional[List[Tuple[str, str]]] = None,
    ) -> list:
        """Convert base64 images/audio + text prompt to Gemini Part list."""
        parts = []
        for img_b64 in (images or []):
            raw = base64.b64decode(img_b64)
            parts.append(types.Part.from_bytes(data=raw, mime_type="image/jpeg"))
        for audio_b64, fmt in (audio or []):
            raw = base64.b64decode(audio_b64)
            mime = f"audio/{fmt}"
            parts.append(types.Part.from_bytes(data=raw, mime_type=mime))
        parts.append(types.Part.from_text(text=prompt))
        return parts

    def _build_gemini_config(
        self,
        task: str,
        system: Optional[str] = None,
        max_tokens: int = 500,
        temperature: float = 0.3,
        response_schema: Optional[Type] = None,
        enable_grounding: Optional[bool] = None,
        prompt: Optional[str] = None,
    ) -> types.GenerateContentConfig:
        """Build GenerateContentConfig for a given task."""
        # Thinking
        thinking_level = THINKING_LEVELS.get(task)
        thinking_config = None
        if thinking_level:
            thinking_config = types.ThinkingConfig(
                thinking_level=getattr(types.ThinkingLevel, thinking_level),
            )
        elif task == "routine":
            thinking_config = types.ThinkingConfig(thinking_budget=0)

        # Google Search grounding (opt-in for strategy)
        tools = None
        if enable_grounding is True:
            tools = [types.Tool(google_search=types.GoogleSearch())]
        elif enable_grounding is None and task == "strategy" and prompt:
            prompt_lower = prompt.lower()
            if any(kw in prompt_lower for kw in GROUNDING_KEYWORDS):
                tools = [types.Tool(google_search=types.GoogleSearch())]
                log.info("Auto-enabled Google Search grounding for strategy query")

        # Structured output
        response_mime_type = None
        schema = None
        if response_schema is not None:
            response_mime_type = "application/json"
            schema = response_schema

        # Safety: BLOCK_NONE for all categories to allow research on controversial topics
        safety_settings = [
            types.SafetySetting(
                category=category,
                threshold=types.HarmBlockThreshold.BLOCK_NONE,
            )
            for category in [
                types.HarmCategory.HARM_CATEGORY_HATE_SPEECH,
                types.HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT,
                types.HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT,
                types.HarmCategory.HARM_CATEGORY_HARASSMENT,
            ]
        ]

        return types.GenerateContentConfig(
            system_instruction=system,
            max_output_tokens=max_tokens,
            temperature=temperature,
            thinking_config=thinking_config,
            tools=tools,
            response_mime_type=response_mime_type,
            response_schema=schema,
            safety_settings=safety_settings,
        )

    @staticmethod
    def _extract_text(resp) -> Optional[str]:
        """Extract text from Gemini response, skipping thought parts."""
        texts = []
        if resp.candidates:
            cand = resp.candidates[0]
            if cand.content and cand.content.parts:
                for part in cand.content.parts:
                    if not getattr(part, "thought", False) and part.text:
                        texts.append(part.text)
        else:
            log.warning("Gemini returned no candidates (finish_reason=%s)", 
                        resp.candidates[0].finish_reason if resp.candidates else "EMPTY")

        return "\n".join(texts) if texts else None

    # ------------------------------------------------------------------
    # Internal: OpenRouter fallback (httpx, OpenAI-compatible)
    # ------------------------------------------------------------------

    def _openrouter_chat(
        self,
        model: str,
        prompt: str,
        system: Optional[str] = None,
        images: Optional[List[str]] = None,
        audio: Optional[List[Tuple[str, str]]] = None,
        max_tokens: int = 500,
        temperature: float = 0.3,
        task: str = "multimodal",
        caller: Optional[str] = None,
    ) -> Optional[str]:
        """OpenRouter fallback via httpx (OpenAI-compatible format)."""
        headers = {
            "Authorization": f"Bearer {self._or_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://livereactioneditor.com",
            "X-Title": "LiveReactionEditor",
        }

        # Build messages
        if images or audio:
            content_parts: List[Dict[str, Any]] = []
            for img_b64 in (images or []):
                content_parts.append({
                    "type": "image_url",
                    "image_url": {"url": f"data:image/jpeg;base64,{img_b64}"},
                })
            for audio_b64, audio_fmt in (audio or []):
                content_parts.append({
                    "type": "input_audio",
                    "input_audio": {"data": audio_b64, "format": audio_fmt},
                })
            content_parts.append({"type": "text", "text": prompt})
            messages = []
            if system:
                messages.append({"role": "system", "content": system})
            messages.append({"role": "user", "content": content_parts})
        else:
            messages = []
            if system:
                messages.append({"role": "system", "content": system})
            messages.append({"role": "user", "content": prompt})

        payload = {
            "model": model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }

        t0 = time.monotonic()
        try:
            with httpx.Client(timeout=120.0) as client:
                resp = client.post(
                    f"{OPENROUTER_BASE}/chat/completions",
                    headers=headers,
                    json=payload,
                )
                resp.raise_for_status()
                data = resp.json()

                choices = data.get("choices", [])
                if not choices:
                    log.error("OpenRouter returned no choices")
                    return None

                text = choices[0].get("message", {}).get("content", "")
                usage = data.get("usage", {})
                latency = int((time.monotonic() - t0) * 1000)

                self._log_usage(
                    provider="openrouter", model=model, task=task,
                    tokens_in=usage.get("prompt_tokens", 0),
                    tokens_out=usage.get("completion_tokens", 0),
                    latency_ms=latency, success=True, caller=caller,
                )
                return text

        except httpx.HTTPStatusError as e:
            log.error("OpenRouter API %d: %s", e.response.status_code,
                      e.response.text[:300])
            return None
        except Exception as e:
            log.error("OpenRouter call failed: %s", e)
            return None

    # ------------------------------------------------------------------
    # Usage / error logging
    # ------------------------------------------------------------------

    def _log_usage(
        self, provider: str, model: str, task: str,
        tokens_in: int, tokens_out: int, latency_ms: int,
        success: bool, caller: Optional[str] = None,
    ):
        """Log API usage to cm_api_usage table."""
        if not self._db_path:
            return
        try:
            import sqlite3
            cost_rates = COST_PER_1M.get(model, (0.0, 0.0))
            est_cost = (tokens_in * cost_rates[0] + tokens_out * cost_rates[1]) / 1_000_000

            with sqlite3.connect(self._db_path) as conn:
                conn.execute(
                    """INSERT INTO cm_api_usage
                       (id, timestamp, provider, model_used, task, caller,
                        tokens_in, tokens_out, est_cost_usd, latency_ms, success)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        str(uuid.uuid4()), datetime.now(timezone.utc).isoformat(),
                        provider, model, task, caller or "",
                        tokens_in, tokens_out, round(est_cost, 6),
                        latency_ms, 1 if success else 0,
                    ),
                )
        except Exception as e:
            log.debug("Usage log write failed: %s", e)

    def _log_system(self, level: str, source: str, message: str, details: str = ""):
        """Log system event to cm_system_logs table."""
        if not self._db_path:
            return
        try:
            import sqlite3
            with sqlite3.connect(self._db_path) as conn:
                conn.execute(
                    """INSERT INTO cm_system_logs
                       (id, timestamp, level, source, message, details)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (
                        str(uuid.uuid4()), datetime.now(timezone.utc).isoformat(),
                        level, source, message, details,
                    ),
                )
        except Exception as e:
            log.debug("System log write failed: %s", e)


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------

_client: Optional[BodaAIClient] = None


def get_client(db_path: Optional[str] = None) -> BodaAIClient:
    """Get or create the singleton BodaAIClient instance."""
    global _client
    if _client is None:
        _client = BodaAIClient(db_path=db_path)
    return _client


def reset_client():
    """Reset the singleton (for testing)."""
    global _client
    _client = None
