"""
Human-like behavior simulation for Playwright automation.

Adds random delays, realistic typing speeds, and natural mouse movements
to make browser automation less detectable. Kept simple for v1 (1-5 accounts).
"""

from __future__ import annotations

import asyncio
import logging
import random
from typing import Optional

log = logging.getLogger(__name__)


async def random_delay(min_s: float = 0.5, max_s: float = 2.0):
    """Sleep for a random duration between min and max seconds."""
    delay = random.uniform(min_s, max_s)
    await asyncio.sleep(delay)


async def human_type(page, selector: str, text: str, clear_first: bool = True):
    """Type text into an element with human-like speed.

    Args:
        page: Playwright page
        selector: CSS selector for the input element
        text: Text to type
        clear_first: Whether to clear the field before typing
    """
    element = page.locator(selector).first
    await element.click()
    await random_delay(0.2, 0.5)

    if clear_first:
        await element.fill("")
        await random_delay(0.1, 0.3)

    # Type character by character with variable speed
    for char in text:
        await element.type(char, delay=random.randint(30, 120))

    await random_delay(0.3, 0.8)


async def human_click(page, selector: str, timeout: float = 10000):
    """Click an element with a small pre-delay.

    Args:
        page: Playwright page
        selector: CSS selector
        timeout: Max wait time in ms for element to appear
    """
    await random_delay(0.3, 1.0)
    await page.locator(selector).first.click(timeout=timeout)
    await random_delay(0.5, 1.5)


async def human_navigate(page, url: str):
    """Navigate to a URL with random delay before and after."""
    await random_delay(0.5, 1.5)
    await page.goto(url, wait_until="domcontentloaded")
    await random_delay(1.0, 3.0)


async def scroll_page(page, direction: str = "down", amount: int = 300):
    """Scroll the page slightly to simulate reading."""
    delta = amount if direction == "down" else -amount
    await page.mouse.wheel(0, delta)
    await random_delay(0.3, 0.8)
