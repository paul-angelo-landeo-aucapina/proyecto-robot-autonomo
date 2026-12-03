#!/usr/bin/env python3
"""Build a YOLO shoe dataset from the public Fashionpedia (4 categories) dataset.

The images and annotations are downloaded on demand from the Hugging Face
datasets-server, so only the rows that are actually used are transferred.
Shoes are the only annotated class (id 0). A small fraction of background
images without shoes is included to reduce false positives.
"""

from __future__ import annotations

import argparse
import json
import random
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
API = "https://datasets-server.huggingface.co/rows"
DATASET = "detection-datasets/fashionpedia_4_categories"
SHOE_CATEGORY = 3  # accessories=0, bags=1, clothing=2, shoes=3


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", default="val", choices=("train", "val"))
    parser.add_argument("--max-shoes", type=int, default=500)
    parser.add_argument("--max-background", type=int, default=100)
    parser.add_argument("--val-fraction", type=float, default=0.15)
    parser.add_argument("--workers", type=int, default=12)
    parser.add_argument("--out", type=Path, default=ROOT / "dataset_shoes")
    parser.add_argument("--seed", type=int, default=42)
    return parser.parse_args()


def fetch_json(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=60) as response:
        return json.loads(response.read().decode("utf-8"))


def fetch_rows(split: str, page: int = 100) -> list[dict]:
    rows: list[dict] = []
    offset = 0
    while True:
        query = urllib.parse.urlencode(
            {"dataset": DATASET, "config": "default", "split": split, "offset": offset, "length": page}
        )
        payload = fetch_json(f"{API}?{query}")
        batch = payload.get("rows", [])
        rows.extend(row["row"] for row in batch)
        total = int(payload.get("num_rows_total", len(rows)))
        print(f"[API] {len(rows)}/{total} filas", flush=True)
        if not batch or len(rows) >= total:
            return rows
        offset += len(batch)


def shoe_boxes(row: dict, width: int, height: int) -> list[tuple[float, float, float, float]]:
    objects = row.get("objects") or {}
    categories = objects.get("category") or []
    boxes = objects.get("bbox") or []
    result = []
    for category, box in zip(categories, boxes):
        if int(category) != SHOE_CATEGORY or len(box) != 4:
            continue
        x1, y1, x2, y2 = (float(v) for v in box)
        # Fashionpedia exports absolute xyxy boxes. Clamp to the image.
        x1, x2 = sorted((max(0.0, x1), min(float(width), x2)))
        y1, y2 = sorted((max(0.0, y1), min(float(height), y2)))
        if x2 - x1 < 4 or y2 - y1 < 4:
            continue
        result.append((x1, y1, x2, y2))
    return result


def download_image(url: str, destination: Path) -> bool:
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(request, timeout=90) as response:
            data = response.read()
        image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        if image is None or image.shape[0] < 32 or image.shape[1] < 32:
            return False
        destination.write_bytes(data)
        return True
    except Exception:
        return False


def main() -> int:
    args = parse_args()
    if args.max_shoes < 20 or not 0.05 <= args.val_fraction <= 0.4:
        print("max-shoes debe ser >= 20 y val-fraction estar entre 0.05 y 0.4.")
        return 2

    rows = fetch_rows(args.split)
    rng = random.Random(args.seed)
    positive: list[tuple[dict, list]] = []
    background: list[dict] = []
    for row in rows:
        boxes = shoe_boxes(row, int(row["width"]), int(row["height"]))
        if boxes:
            positive.append((row, boxes))
        else:
            background.append(row)
    rng.shuffle(positive)
    rng.shuffle(background)
    selected = positive[: args.max_shoes]
    selected += [(row, []) for row in background[: args.max_background]]
    if not selected:
        print("No se encontraron filas con anotaciones de zapatos.")
        return 2
    print(f"Imágenes con zapatos disponibles: {len(positive)} | seleccionadas: {len(selected)}")

    out = args.out.expanduser().resolve()
    for split in ("train", "val"):
        (out / "images" / split).mkdir(parents=True, exist_ok=True)
        (out / "labels" / split).mkdir(parents=True, exist_ok=True)

    # Download first (parallel), then split so every accepted image is written once.
    rng.shuffle(selected)
    val_count = max(1, round(len(selected) * args.val_fraction))
    val_indices = set(rng.sample(range(len(selected)), val_count))
    tasks = []
    def worker(index: int, row: dict, boxes: list) -> tuple[int, Path, list] | None:
        split = "val" if index in val_indices else "train"
        stem = f"fashion_{row['image_id']:08d}"
        image_path = out / "images" / split / f"{stem}.jpg"
        if not image_path.exists():
            if not download_image(row["image"]["src"], image_path):
                return None
        return index, image_path, boxes

    written = 0
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futures = [pool.submit(worker, i, row, boxes) for i, (row, boxes) in enumerate(selected)]
        for future in as_completed(futures):
            outcome = future.result()
            if outcome is None:
                continue
            index, image_path, boxes = outcome
            split = image_path.parent.name
            label_path = out / "labels" / split / f"{image_path.stem}.txt"
            lines = []
            for x1, y1, x2, y2 in boxes:
                width, height = int(selected[index][0]["width"]), int(selected[index][0]["height"])
                xc, yc = (x1 + x2) / 2 / width, (y1 + y2) / 2 / height
                bw, bh = (x2 - x1) / width, (y2 - y1) / height
                lines.append(f"0 {xc:.6f} {yc:.6f} {bw:.6f} {bh:.6f}")
            label_path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
            written += 1
            if written % 25 == 0:
                print(f"[DOWNLOAD] {written}/{len(selected)}", flush=True)

    (out / "data.yaml").write_text(
        "# Zapatos (Fashionpedia, CC BY 4.0) - generado por build_shoe_dataset.py\n"
        "path: .\n"
        "train: images/train\n"
        "val: images/val\n"
        "nc: 1\n"
        "names:\n"
        "  0: shoe\n",
        encoding="utf-8",
    )
    print(f"OK: {written} imágenes en {out}")
    print(f"DATA_YAML={out / 'data.yaml'}")
    return 0 if written else 2


if __name__ == "__main__":
    raise SystemExit(main())
