"""
Content Manager — AI-powered content classification, scheduling, and upload orchestration.

Scans finished content from the long-form editor and Shorts Factory,
classifies it via LLM, generates platform-specific metadata, schedules
uploads across multiple YouTube accounts, and creates upload jobs for
the Playwright-based uploader.

Pipeline:
  1. Scan edited/ and exported/ directories for new content
  2. Transcribe + classify via LLM (topic, energy, virality)
  3. Generate metadata (title, description, tags)
  4. Schedule to accounts respecting caps and timing rules
  5. Create upload jobs for the Playwright worker
"""
