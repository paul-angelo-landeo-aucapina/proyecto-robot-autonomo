#!/usr/bin/env python3
"""Small bounding-box annotator for frames captured with the robot camera.

Classes: 0=person, 1=shoe, 2=backpack, 3=chair.

Keys:
    0-3       select class for the next box
    drag      draw a box with the selected class
    s         save current labels
    n / p     save + next / previous image
    d         delete last box
    c         clear all boxes
    q / ESC   save + quit

Labels are written to ``<folder>/labels/<image>.txt`` in YOLO format.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parent))
from image_utils import imread

ROOT = Path(__file__).resolve().parents[3]
NAMES = ["person", "shoe", "backpack", "chair"]
COLORS = [(0, 220, 0), (255, 160, 0), (0, 120, 255), (255, 0, 180)]
EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", type=Path, required=True, help="Folder with captured images")
    parser.add_argument("--max-size", type=int, default=1100, help="Preview max width/height")
    return parser.parse_args()


def load_labels(path: Path) -> list[list[float]]:
    boxes = []
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) == 5:
                boxes.append([float(v) for v in parts])
    return boxes


def save_labels(path: Path, boxes: list[list[float]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(" ".join(f"{v:.6f}" for v in box) for box in boxes) + ("\n" if boxes else ""),
                    encoding="utf-8")


def main() -> int:
    args = parse_args()
    source = args.source.expanduser().resolve()
    images = sorted(p for p in source.iterdir() if p.is_file() and p.suffix.lower() in EXTENSIONS)
    if not images:
        print(f"No hay imágenes en {source}")
        return 2
    labels_dir = source / "labels"

    index = 0
    selected_class = 0
    boxes: list[list[float]] = []
    drag_start = None
    drag_end = None

    def mouse(event, x, y, flags, param):
        nonlocal drag_start, drag_end
        if event == cv2.EVENT_LBUTTONDOWN:
            drag_start = (x, y)
            drag_end = (x, y)
        elif event == cv2.EVENT_MOUSEMOVE and drag_start is not None:
            drag_end = (x, y)
        elif event == cv2.EVENT_LBUTTONUP and drag_start is not None:
            drag_end = (x, y)
            if abs(drag_end[0] - drag_start[0]) > 4 and abs(drag_end[1] - drag_start[1]) > 4:
                x1, x2 = sorted((drag_start[0], drag_end[0]))
                y1, y2 = sorted((drag_start[1], drag_end[1]))
                # Stored in preview pixels; converted to YOLO on save.
                boxes.append([float(selected_class), float(x1), float(y1), float(x2), float(y2)])
            drag_start = drag_end = None

    cv2.namedWindow("Anotador YOLO", cv2.WINDOW_AUTOSIZE)
    cv2.setMouseCallback("Anotador YOLO", mouse)
    print("Clases: 0=person 1=shoe 2=backpack 3=chair | s=guardar n=siguiente p=anterior d=borrar q=salir")

    while 0 <= index < len(images):
        image_path = images[index]
        image = imread(image_path)
        if image is None:
            index += 1
            continue
        height, width = image.shape[:2]
        scale = min(1.0, args.max_size / max(width, height))
        preview_w, preview_h = max(1, int(width * scale)), max(1, int(height * scale))
        boxes = []  # reload labels for this image
        label_path = labels_dir / f"{image_path.stem}.txt"
        for cls, xc, yc, bw, bh in load_labels(label_path):
            boxes.append([
                cls,
                (xc - bw / 2) * preview_w,
                (yc - bh / 2) * preview_h,
                (xc + bw / 2) * preview_w,
                (yc + bh / 2) * preview_h,
            ])

        while True:
            preview = cv2.resize(image, (preview_w, preview_h), interpolation=cv2.INTER_AREA)
            for cls, x1, y1, x2, y2 in boxes:
                cid = int(max(0, min(3, cls)))
                cv2.rectangle(preview, (int(x1), int(y1)), (int(x2), int(y2)), COLORS[cid], 2)
                cv2.putText(preview, NAMES[cid], (int(x1), max(18, int(y1) - 5)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.55, COLORS[cid], 2)
            if drag_start and drag_end:
                cv2.rectangle(preview, drag_start, drag_end, COLORS[selected_class], 1)
            cv2.rectangle(preview, (0, 0), (preview_w, 46), (25, 25, 25), -1)
            cv2.putText(preview, f"{index + 1}/{len(images)} {image_path.name} | clase={selected_class} {NAMES[selected_class]}",
                        (8, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
            cv2.putText(preview, "0-3 clase | drag caja | s guardar | n/p imagen | d borrar | q salir",
                        (8, 39), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (210, 210, 210), 1)
            cv2.imshow("Anotador YOLO", preview)
            key = cv2.waitKey(20) & 0xFF
            if key in (ord("q"), 27):
                save_labels(label_path, boxes_to_labels(boxes, width, height, scale))
                cv2.destroyAllWindows()
                return 0
            if key in (ord("0"), ord("1"), ord("2"), ord("3")):
                selected_class = int(chr(key))
            elif key == ord("s"):
                save_labels(label_path, boxes_to_labels(boxes, width, height, scale))
                print(f"Guardado {label_path.name}: {len(boxes)} cajas")
            elif key == ord("d") and boxes:
                boxes.pop()
            elif key == ord("c"):
                boxes.clear()
            elif key in (ord("n"), ord("p")):
                save_labels(label_path, boxes_to_labels(boxes, width, height, scale))
                index += 1 if key == ord("n") else -1
                index = max(0, min(len(images) - 1, index))
                break

    cv2.destroyAllWindows()
    return 0


def boxes_to_labels(boxes: list[list[float]], width: int, height: int, scale: float) -> list[list[float]]:
    rows = []
    for cls, x1, y1, x2, y2 in boxes:
        x1, x2 = sorted((x1 / scale, x2 / scale))
        y1, y2 = sorted((y1 / scale, y2 / scale))
        x1, x2 = max(0.0, min(width, x1)), max(0.0, min(width, x2))
        y1, y2 = max(0.0, min(height, y1)), max(0.0, min(height, y2))
        xc, yc = (x1 + x2) / 2 / width, (y1 + y2) / 2 / height
        bw, bh = (x2 - x1) / width, (y2 - y1) / height
        if bw > 0 and bh > 0:
            rows.append([int(cls), xc, yc, bw, bh])
    return rows


if __name__ == "__main__":
    raise SystemExit(main())
