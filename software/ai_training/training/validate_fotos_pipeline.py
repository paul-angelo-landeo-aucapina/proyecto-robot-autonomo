#!/usr/bin/env python3
"""Validate the final shoe + chair detector on the user's FOTOS folder."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2
from ultralytics import YOLO

from image_utils import imread, imwrite

ROOT = Path(__file__).resolve().parents[3]
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, default=ROOT / "software/ai_training/models/robot_shoes_best.pt")
    parser.add_argument("--conf", type=float, default=0.25)
    parser.add_argument("--imgsz", type=int, default=384)
    parser.add_argument("--chairs", action="store_true")
    parser.add_argument("--chair-model", type=Path, default=ROOT / "yolo11n.pt")
    parser.add_argument("--out", type=Path, default=ROOT / "work/fotos_pipeline_validation")
    args = parser.parse_args()

    if not args.model.is_file():
        print(f"No existe el modelo: {args.model}")
        return 2
    args.out.mkdir(parents=True, exist_ok=True)
    model = YOLO(str(args.model))
    chair_model = YOLO(str(args.chair_model)) if args.chairs and args.chair_model.is_file() else None
    rows = []
    shoe_total = shoe_hits = chair_total = chair_hits = 0
    for image_path in sorted(p for p in (ROOT / "FOTOS").iterdir() if p.suffix.lower() in IMAGE_SUFFIXES):
        is_shoe = image_path.name.lower().startswith(("zapat", "shoe"))
        image = imread(image_path)
        if image is None:
            continue
        result = model.predict(image, imgsz=args.imgsz, conf=args.conf, verbose=False)[0]
        shoe_boxes = [float(box.conf[0]) for box in result.boxes]
        for box in result.boxes:
            x1, y1, x2, y2 = (int(v) for v in box.xyxy[0].tolist())
            cv2.rectangle(image, (x1, y1), (x2, y2), (0, 220, 0), 2)
            cv2.putText(image, f"zapato {float(box.conf[0]):.2f}", (x1, max(18, y1 - 6)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 220, 0), 2)
        chair_boxes = []
        if chair_model is not None:
            chair_result = chair_model.predict(image, imgsz=640, conf=args.conf, classes=[56], verbose=False)[0]
            chair_boxes = [float(box.conf[0]) for box in chair_result.boxes]
            for box in chair_result.boxes:
                x1, y1, x2, y2 = (int(v) for v in box.xyxy[0].tolist())
                cv2.rectangle(image, (x1, y1), (x2, y2), (0, 165, 255), 2)
                cv2.putText(image, f"silla {float(box.conf[0]):.2f}", (x1, max(18, y1 - 6)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 165, 255), 2)
        name = image_path.stem.replace(" ", "_")
        imwrite(args.out / f"{name}_annotated.jpg", image)
        if is_shoe:
            shoe_total += 1
            shoe_hits += int(bool(shoe_boxes))
        else:
            chair_total += 1
            chair_hits += int(bool(chair_boxes))
        rows.append({
            "image": image_path.name,
            "type": "shoe" if is_shoe else "classroom",
            "shoes": len(shoe_boxes),
            "shoe_conf_max": round(max(shoe_boxes), 3) if shoe_boxes else 0.0,
            "chairs": len(chair_boxes),
            "chair_conf_max": round(max(chair_boxes), 3) if chair_boxes else 0.0,
        })
        print(f"{image_path.name:28s} zapatos={len(shoe_boxes)} sillas={len(chair_boxes)}")
    summary = {
        "model": str(args.model),
        "conf": args.conf,
        "shoe_images_detected": f"{shoe_hits}/{shoe_total}",
        "classroom_images_with_chairs": f"{chair_hits}/{chair_total}",
        "rows": rows,
    }
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "rows"}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
