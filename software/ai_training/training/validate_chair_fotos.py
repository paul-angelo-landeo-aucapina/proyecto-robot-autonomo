"""Validate the COCO chair detector on the user's classroom photos."""

from pathlib import Path

import cv2
from ultralytics import YOLO

ROOT = Path(__file__).resolve().parents[3]
NAMES = ["2.jpeg", "3.jpeg", "4.jpeg", "5.jpeg", "6.jpeg", "7.jpeg", "8.jpeg", "foto 1.jpeg"]
OUT = ROOT / "work" / "fotos_chair_coco"


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    model = YOLO(str(ROOT / "yolo11n.pt"))
    total = 0
    for name in NAMES:
        path = ROOT / "FOTOS" / name
        image = cv2.imread(str(path))
        if image is None:
            continue
        result = model.predict(image, imgsz=640, conf=0.25, classes=[56], verbose=False)[0]
        count = 0
        for box in result.boxes:
            x1, y1, x2, y2 = (int(v) for v in box.xyxy[0].tolist())
            cv2.rectangle(image, (x1, y1), (x2, y2), (0, 165, 255), 2)
            cv2.putText(image, f"silla {float(box.conf[0]):.2f}", (x1, max(18, y1 - 6)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 165, 255), 2)
            count += 1
        total += count
        cv2.imwrite(str(OUT / name), image)
        print(f"{name}: {count} sillas")
    print(f"TOTAL: {total} sillas detectadas en {len(NAMES)} fotos")
    print(f"Salida: {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
