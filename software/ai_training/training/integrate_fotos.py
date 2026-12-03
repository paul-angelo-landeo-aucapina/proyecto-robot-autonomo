"""Integrate the user's FOTOS folder into the shoe dataset.

Shoe photos get hand-checked boxes (or a full-frame box for product crops named
"zapatilla*"). Classroom/chair photos are added as hard negatives. Images are
hashed so re-running the script does not duplicate content when the user
renames files.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import cv2

from image_utils import imread, imwrite

ROOT = Path(__file__).resolve().parents[3]
FOTOS = ROOT / "FOTOS"
DATASET = ROOT / "dataset_shoes"

# Hand-checked boxes for the photos supplied on 2 Dec 2026. Missing names are
# skipped, so the script still works after the user reorganises the folder.
SHOE_BOXES = {
    "2.jpg": [(230, 238, 358, 330), (518, 216, 642, 310)],
    "3.jpg": [(30, 258, 195, 440), (210, 62, 420, 395)],
    "4.jpg": [(48, 330, 395, 515)],
    "foto 1.jpg": [(148, 222, 338, 418), (342, 218, 545, 405)],
    "zapatilla blanca.png": [(4, 24, 211, 192)],
    "zapatilla celeste.png": [(4, 8, 453, 212)],
    "zapatilla negra.png": [(8, 28, 284, 358)],
    "zapatilla plomo.png": [(4, 14, 303, 133)],
    "zapatilla roja.jpg.png": [(8, 8, 162, 76)],
}
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def safe_stem(name: str) -> str:
    return "fotos_" + Path(name).stem.replace(" ", "_").replace(".jpg", "")


def main() -> int:
    preview = ROOT / "work" / "fotos_preview"
    preview.mkdir(parents=True, exist_ok=True)
    (DATASET / "images" / "train").mkdir(parents=True, exist_ok=True)
    (DATASET / "labels" / "train").mkdir(parents=True, exist_ok=True)

    existing = {digest(path) for path in (DATASET / "images").rglob("*") if path.is_file()}
    added_shoes = added_negatives = skipped = 0
    box_count = 0
    for source in sorted(p for p in FOTOS.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES):
        name = source.name
        fingerprint = digest(source)
        if fingerprint in existing:
            print(f"[SKIP duplicada] {name}")
            skipped += 1
            continue
        image = imread(source)
        if image is None:
            print(f"[SKIP ilegible] {name}")
            skipped += 1
            continue
        height, width = image.shape[:2]
        is_shoe = name in SHOE_BOXES or name.lower().startswith(("zapat", "shoe"))
        boxes = SHOE_BOXES.get(name)
        if is_shoe and not boxes:
            boxes = [(3, 3, width - 3, height - 3)]
            print(f"[WARN] {name}: sin caja manual, se usa el marco completo")
        rows = []
        if is_shoe and boxes:
            for x1, y1, x2, y2 in boxes:
                x1, x2 = max(0, x1), min(width, x2)
                y1, y2 = max(0, y1), min(height, y2)
                xc, yc = (x1 + x2) / 2 / width, (y1 + y2) / 2 / height
                bw, bh = (x2 - x1) / width, (y2 - y1) / height
                rows.append(f"0 {xc:.6f} {yc:.6f} {bw:.6f} {bh:.6f}")
                cv2.rectangle(image, (x1, y1), (x2, y2), (0, 220, 0), 2)
                box_count += 1
            stem = safe_stem(name)
            imwrite(preview / f"{stem}.jpg", image)
            added_shoes += 1
            print(f"[SHOE] {name}: {len(rows)} cajas")
        else:
            stem = "fotos_neg_" + safe_stem(name)[6:]
            added_negatives += 1
            print(f"[NEGATIVO] {name}")
        if any((DATASET / "images" / "train" / f"{stem}{ext}").exists() for ext in (".jpg", ".jpeg", ".png")):
            print(f"[SKIP ya existe] {stem}")
            skipped += 1
            continue
        shutil.copy2(source, DATASET / "images" / "train" / f"{stem}{source.suffix.lower()}")
        (DATASET / "labels" / "train" / f"{stem}.txt").write_text("\n".join(rows) + ("\n" if rows else ""),
                                                                   encoding="utf-8")
        existing.add(fingerprint)

    train_images = list((DATASET / "images/train").glob("*.*"))
    dataset_shoes = [p for p in train_images if p.name.startswith("fotos_") and not p.name.startswith("fotos_neg_")]
    dataset_negatives = [p for p in train_images if p.name.startswith("fotos_neg_")]
    summary = {
        "added_shoe_images": added_shoes,
        "added_shoe_boxes": box_count,
        "added_negatives": added_negatives,
        "skipped": skipped,
        "train_images": len(train_images),
        "dataset_fotos_shoe_images": len(dataset_shoes),
        "dataset_fotos_negative_images": len(dataset_negatives),
        "preview": str(preview),
    }
    (ROOT / "work" / "fotos_integration.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
