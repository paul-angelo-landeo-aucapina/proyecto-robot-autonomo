#!/usr/bin/env python3
"""Import downloaded images into the project dataset with reviewable COCO pseudo-labels."""

from __future__ import annotations

import argparse
import hashlib
import random
import shutil
from pathlib import Path

import cv2
from ultralytics import YOLO

from image_utils import imread

ROOT = Path(__file__).resolve().parents[3]
COCO_TO_LOCAL = {0: 0, 24: 1, 28: 2, 39: 3, 56: 4, 57: 5, 58: 6, 59: 7, 60: 8, 62: 9, 63: 10}
EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True, help="Carpeta con imágenes descargadas")
    parser.add_argument("--dataset", type=Path, default=ROOT / "dataset_indoor")
    parser.add_argument("--weights", type=Path, default=ROOT / "yolo11n.pt")
    parser.add_argument("--conf", type=float, default=0.25)
    parser.add_argument("--val-fraction", type=float, default=0.2)
    parser.add_argument("--imgsz", type=int, default=640)
    args = parser.parse_args()
    source = args.source.expanduser().resolve()
    dataset = args.dataset.expanduser().resolve()
    weights = args.weights.expanduser().resolve()
    if not source.is_dir():
        parser.error(f"No existe la carpeta de imágenes: {source}")
    if not weights.is_file():
        parser.error(f"No existe el modelo COCO para auto-etiquetar: {weights}")
    if not 0.05 <= args.val_fraction <= 0.5 or not 0.01 <= args.conf <= 0.95:
        parser.error("val-fraction debe estar entre 0.05 y 0.5; conf entre 0.01 y 0.95.")
    files = sorted(p for p in source.rglob("*") if p.is_file() and p.suffix.lower() in EXTENSIONS)
    if not files:
        parser.error(f"No se encontraron imágenes en {source}")

    for split in ("train", "val"):
        (dataset / "images" / split).mkdir(parents=True, exist_ok=True)
        (dataset / "labels" / split).mkdir(parents=True, exist_ok=True)
    model = YOLO(str(weights))
    rng = random.Random(42)
    accepted = skipped = 0
    counts = [0] * len(COCO_TO_LOCAL)
    for index, image_path in enumerate(files, 1):
        frame = imread(image_path)
        if frame is None:
            print(f"[SKIP ilegible] {image_path}")
            skipped += 1
            continue
        result = model.predict(frame, imgsz=args.imgsz, conf=args.conf, classes=list(COCO_TO_LOCAL), verbose=False)[0]
        if result.boxes is None or len(result.boxes) == 0:
            print(f"[SKIP sin detecciones] {image_path.name}")
            skipped += 1
            continue
        h, w = frame.shape[:2]
        rows = []
        for box in result.boxes:
            coco_id = int(box.cls[0].item())
            if coco_id not in COCO_TO_LOCAL:
                continue
            xc, yc, bw, bh = (float(v) for v in box.xywhn[0].tolist())
            rows.append(f"{COCO_TO_LOCAL[coco_id]} {xc:.6f} {yc:.6f} {bw:.6f} {bh:.6f}")
            counts[COCO_TO_LOCAL[coco_id]] += 1
        if not rows:
            skipped += 1
            continue
        digest = hashlib.sha256(str(image_path).encode("utf-8") + image_path.read_bytes()[:4096]).hexdigest()[:12]
        stem = f"download_{digest}_{image_path.stem}"
        split = "val" if rng.random() < args.val_fraction else "train"
        dest_image = dataset / "images" / split / f"{stem}{image_path.suffix.lower()}"
        dest_label = dataset / "labels" / split / f"{stem}.txt"
        if dest_image.exists() or dest_label.exists():
            print(f"[SKIP duplicada] {image_path.name}")
            skipped += 1
            continue
        shutil.copy2(image_path, dest_image)
        dest_label.write_text("\n".join(rows) + "\n", encoding="utf-8")
        accepted += 1
        print(f"[{split.upper()} {accepted}/{len(files)}] {image_path.name}")
    print(f"Importadas: {accepted} | omitidas: {skipped} | cajas/clase (IDs 0-10): {counts}")
    print("IMPORTANTE: las etiquetas son predicciones automáticas; revisar y corregir en una herramienta de anotación antes de entrenar.")
    return 0 if accepted else 2


if __name__ == "__main__":
    raise SystemExit(main())
