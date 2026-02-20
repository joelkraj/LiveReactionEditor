#!/usr/bin/env python3
import sys
sys.path.insert(0, '.')
from core.shorts_factory.compositor import _detect_desktop_content

# Test on clip 001 at 289s
result = _detect_desktop_content(
    r"C:\Users\Yeyian PC\Videos\ContentBot\shorts_factory\inbox\17.mp4",
    292
)
print(f"Result: {result}")
print(f"Width: {result[0]}, Height: {result[1]}")
print(f"X: {result[2]}, Y: {result[3]}")
print(f"Stretch: {result[4] if len(result) > 4 else 'N/A'}")
