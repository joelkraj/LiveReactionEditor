import cv2
import numpy as np
import matplotlib.pyplot as plt

img_path = r"C:\Users\Yeyian PC\Desktop\LiveReactionEditor\LiveReactionEditor-v3\source_frame_check_23s.png"
img = cv2.imread(img_path)
gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
gray_crop = gray[152:1048, 1920:3840]

col_brightness = np.mean(gray_crop, axis=0)

plt.figure(figsize=(15, 5))
plt.plot(col_brightness)
plt.title("Column Brightness (Desktop Half, Rows 152-1048)")
plt.axhline(y=40, color='r', linestyle='--', label='Threshold=40')
plt.legend()
plt.savefig("brightness_profile.png")
print("Saved brightness profile.")
