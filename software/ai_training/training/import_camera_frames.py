#!/usr/bin/env python3
"""Import an annotated camera capture folder into ``dataset_robot``.

Only images with a label file are imported. An empty label file is valid and
means "hard negative" (no person/shoe/backpack/chair). This prevents unlabelled
frames from silently becoming false negatives.

Example:
    python import_camera_frames.py --source work/camera_capture/20261202_193000
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import shutil
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DATASET = ROOT / "dataset_robot"
EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--dataset", type=Path, default=DATASET)
    parser.add_argument("--val-fraction", type=float, default=0.2)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--prefix", default="cam")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    source = args.source.expanduser().resolve()
    dataset = args.dataset.expanduser().resolve()
    if not source.is_dir():
        print(f"No existe la carpeta: {source}")
        return 2
    labels_dir = source / "labels"
    if not labels_dir.is_dir():
        print(f"No existe {labels_dir}. Anota primero con annotate_camera_frames.py")
        return 2

    existing = {digest(path) for path in (dataset / "images").rglob("*") if path.is_file()}
    images = sorted(p for p in source.iterdir() if p.is_file() and p.suffix.lower() in EXTENSIONS)
    rng = random.Random(args.seed)
    added = Counter()
    skipped = Counter()
    added_files = []
    for image_path in images:
        label_path = labels_dir / f"{image_path.stem}.txt"
        if not label_path.is_file():
            skipped["sin etiqueta"] += 1
            continue
        rows = []
        valid = True
        for line in label_path.read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if not parts:
                continue
            if len(parts) != 5:
                valid = False
                break
            try:
                cls = int(float(parts[0]))
                values = [float(v) for v in parts[1:]]
            except ValueError:
                valid = False
                break
            if cls not in range(4) or any(v < 0 or v > 1 for v in values):
                valid = False
                break
            rows.append(f"{cls} " + " ".join(f"{v:.6f}" for v in values))
        if not valid:
            skipped["etiqueta inválida"] += 1
            continue
        fingerprint = digest(image_path)
        if fingerprint in existing:
            skipped["duplicada"] += 1
            continue
        split = "val" if rng.random() < args.val_fraction else "train"
        stem = f"{args.prefix}_{image_path.stem}"
        dest_image = dataset / "images" / split / f"{stem}{image_path.suffix.lower()}"
        dest_label = dataset / "labels" / split / f"{stem}.txt"
        dest_image.parent.mkdir(parents=True, exist_ok=True)
        dest_label.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(image_path, dest_image)
        dest_label.write_text("\n".join(rows) + ("\n" if rows else ""), encoding="utf-8")
        existing.add(fingerprint)
        added[split] += 1
        added_files.append({"split": split, "image": str(dest_image), "boxes": len(rows)})
        print(f"[{split.upper()}] {image_path.name} ({len(rows)} cajas)")

    summary = {
        "source": str(source),
        "added": dict(added),
        "skipped": dict(skipped),
        "files": added_files,
    }
    (dataset / "last_camera_import.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"added": dict(added), "skipped": dict(skipped)}, indent=2, ensure_ascii=False))
    return 0 if sum(added.values()) else 2


if __name__ == "__main__":
    raise SystemExit(main())
