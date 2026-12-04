import cv2
import os

names = ["2.jpg", "3.jpg", "4.jpg", "foto 1.jpg"]
for name in names:
    path = os.path.join("FOTOS", name)
    image = cv2.imread(path)
    if image is None:
        continue
    h, w = image.shape[:2]
    for x in range(0, w, 50):
        cv2.line(image, (x, 0), (x, h), (0, 255, 0), 1)
        cv2.putText(image, str(x), (x + 2, 14), cv2.FONT_HERSHEY_SIMPLEX, 0.35, (0, 255, 0), 1)
    for y in range(0, h, 50):
        cv2.line(image, (0, y), (w, y), (0, 255, 0), 1)
        cv2.putText(image, str(y), (2, y + 12), cv2.FONT_HERSHEY_SIMPLEX, 0.35, (0, 255, 0), 1)
    cv2.imwrite(os.path.join("work", "grid_" + name.replace(" ", "_")), image)
print("done")
