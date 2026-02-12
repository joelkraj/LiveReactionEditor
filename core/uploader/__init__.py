"""
Playwright-based Upload Worker — local YouTube uploader with human-assist.

Manages persistent browser profiles per account, uploads videos to YouTube
Studio via Playwright automation, and pauses for human intervention when
login/CAPTCHA/2FA is required.

Components:
  - profiles.py     — Persistent Chromium profile management
  - state_machine.py — Upload job state machine with intervention states
  - human_behavior.py — Human-like delays and interactions
  - worker.py       — Sequential job processor
  - artifacts.py    — Screenshot capture on failures
  - adapters/youtube.py — YouTube Studio automation steps
"""
