"""
Shorts Factory — Intentional scrolling session → exported 9:16 reaction shorts.

Separate pipeline from the long-form shorts generator.
Processes OBS 4K side-by-side recordings (webcam left, desktop right)
where the creator scrolls YouTube Shorts / TikTok / Instagram / Reddit / X / iFunny
and reacts to content.

Pipeline:
  1. Ingest session recording + hotkey markers
  2. Detect clips via desktop audio boundaries + voice activity + hotkey correlation
  3. Score and rank detected clips
  4. Export selected clips as 9:16 vertical video (desktop top, webcam bottom)
"""
