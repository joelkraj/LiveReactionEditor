
import os
import time
from pathlib import Path

inbox = Path(r"C:\Users\Yeyian PC\Videos\ContentBot\shorts_factory\inbox")
video = inbox / "10000.mp4"
marker = inbox / "feb16_2_markers.json"

print(f"Inbox: {inbox}")

if video.exists():
    v_mtime = video.stat().st_mtime
    print(f"Video: {video.name} mtime={v_mtime} ({time.ctime(v_mtime)})")
else:
    print(f"Video not found: {video}")
    v_mtime = None

if marker.exists():
    m_mtime = marker.stat().st_mtime
    print(f"Marker: {marker.name} mtime={m_mtime} ({time.ctime(m_mtime)})")
else:
    print(f"Marker not found: {marker}")
    m_mtime = None

if v_mtime and m_mtime:
    diff = abs(v_mtime - m_mtime)
    print(f"Difference: {diff:.2f} seconds")
    print(f"Within 120s window? {diff <= 120}")
