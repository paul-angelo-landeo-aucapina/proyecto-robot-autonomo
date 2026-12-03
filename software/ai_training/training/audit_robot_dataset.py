#!/usr/bin/env python3
"""Audit dataset_robot: images, labels, class balance and split leakage."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
NAMES = {0: "person", 1: "shoe", 2: "backpack", 3: "chair"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=ROOT / "dataset_robot")
    parser.add_argument("--out", type=Path, default=ROOT / "dataset_robot" / "audit.json")
    return parser.parse_args()


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    args = parse_args()
    root = args.dataset.expanduser().resolve()
    report = {"dataset": str(root), "splits": {}, "errors": [], "duplicate_hashes": []}
    hashes: dict[str, list[str]] = {}
    for split in ("train", "val"):
        images = sorted((root / "images" / split).glob("*.*"))
        counts = Counter()
        empty = 0
        tiny = 0
        corrupt = 0
        for image_path in images:
            data = np.fromfile(str(image_path), dtype=np.uint8)
            image = cv2.imdecode(data, cv2.IMREAD_COLOR) if data.size else None
            if image is None:
                corrupt += 1
                report["errors"].append(f"imagen ilegible: {image_path}")
                continue
            height, width = image.shape[:2]
            hashes.setdefault(digest(image_path), []).append(str(image_path))
            label = root / "labels" / split / f"{image_path.stem}.txt"
            rows = [line.split() for line in label.read_text(encoding="utf-8").splitlines() if line.strip()] \
                if label.is_file() else []
            if not rows:
                empty += 1
            for row in rows:
                if len(row) != 5:
                    report["errors"].append(f"{label}: se esperan 5 columnas")
                    continue
                try:
                    cls = int(float(row[0]))
                    xc, yc, bw, bh = (float(v) for v in row[1:])
                except ValueError:
                    report["errors"].append(f"{label}: valores no numéricos")
                    continue
                if cls not in NAMES:
                    report["errors"].append(f"{label}: clase {cls} fuera de rango")
                    continue
                if not (0 <= xc <= 1 and 0 <= yc <= 1 and 0 < bw <= 1 and 0 < bh <= 1):
                    report["errors"].append(f"{label}: coordenadas fuera de rango {row}")
                    continue
                if bw * bh < 0.0005:
                    tiny += 1
                counts[NAMES[cls]] += 1
        report["splits"][split] = {
            "images": len(images),
            "corrupt": corrupt,
            "empty_labels": empty,
            "tiny_boxes": tiny,
            "instances": dict(counts),
        }
    report["duplicate_hashes"] = [paths for paths in hashes.values() if len(paths) > 1]
    (args.out).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 1 if report["errors"] or report["duplicate_hashes"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
