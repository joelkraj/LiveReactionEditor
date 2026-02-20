import cv2

img_path = r"C:\Users\Yeyian PC\Desktop\LiveReactionEditor\LiveReactionEditor-v3\source_frame_check_23s.png"
img = cv2.imread(img_path)
desktop = img[152:1048, 1920:3840]

cv2.imwrite("slice_0_100.jpg", desktop[:, :100])
cv2.imwrite("slice_100_780.jpg", desktop[:, 100:780])
cv2.imwrite("slice_780_1283.jpg", desktop[:, 780:1283])
cv2.imwrite("slice_1283_1920.jpg", desktop[:, 1283:])
