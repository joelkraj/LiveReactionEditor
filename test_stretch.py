#!/usr/bin/env python3
# Test stretch mode logic

desk_w, desk_h = 1100, 890
desk_x, desk_y = 2330, 80
use_stretch_mode = True

cc = {
    "crop_x": 0, "crop_y": 0, "crop_w": desk_w, "crop_h": desk_h,
    "scale_mode": "stretch_fill"
}

merged_x = desk_x + cc["crop_x"]
merged_y = desk_y + cc["crop_y"]
merged_w = cc["crop_w"]
merged_h = cc["crop_h"]

print(f"Merged crop: {merged_w}x{merged_h} @ ({merged_x},{merged_y})")
print(f"use_stretch_mode: {use_stretch_mode}")
print(f"cc[scale_mode]: {cc['scale_mode']}")

if use_stretch_mode or cc["scale_mode"] == "stretch_fill":
    print("STRETCH MODE ENTERED")
    desktop_filter = f"[0:v]crop={merged_w}:{merged_h}:{merged_x}:{merged_y}"
    desktop_filter += ",scale=1080:1248:flags=lanczos"
    desktop_filter += ",setsar=1:1[desktop];"
    print(f"Filter: {desktop_filter}")
else:
    print("STRETCH MODE SKIPPED")
