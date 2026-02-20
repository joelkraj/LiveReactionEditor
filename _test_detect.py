import cv2
import numpy as np
import logging

logging.basicConfig(level=logging.DEBUG)
log = logging.getLogger("test")

def test(img_path):
    img = cv2.imread(img_path)
    if img is None:
        print("Failed to load image")
        return
        
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    
    gray_crop = gray[152:1048, 1920:3840]
    
    col_brightness = np.mean(gray_crop, axis=0)
    
    left_search_end = 300
    left_dark_mask = col_brightness[:left_search_end] < 40
    
    left_anchor = None
    for x in range(left_search_end - 1, -1, -1):
        if left_dark_mask[x]:
            if x >= 5 and np.all(left_dark_mask[x-5:x+1]):
                left_anchor = x + 1
                break
                
    print(f"left_anchor: {left_anchor}")
    
    if left_anchor is not None:
        right_search_start = left_anchor + 300
        right_search_end = 1500
        right_dark_mask = col_brightness[right_search_start:right_search_end] < 40

        right_anchor = None
        for i, is_dark in enumerate(right_dark_mask):
            if is_dark:
                if i + 5 < len(right_dark_mask) and np.all(right_dark_mask[i:i+6]):
                    right_anchor = right_search_start + i
                    break
        print(f"right_anchor: {right_anchor}")

test(r"C:\Users\Yeyian PC\Desktop\LiveReactionEditor\LiveReactionEditor-v3\source_frame_check_23s.png")
