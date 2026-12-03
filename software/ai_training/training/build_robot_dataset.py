#!/usr/bin/env python3
"""Build a balanced 4-class robot vision dataset with real context images.

Classes: 0=person, 1=shoe, 2=backpack, 3=chair.

Sources:
  * Fashionpedia shoes already in ``dataset_shoes`` (CC BY 4.0).
  * The user's ``FOTOS`` crops (shoes, backpacks, chairs, legs, hands).
  * COCO 2017 person/backpack/chair images (CC BY 4.0), downloaded on demand.

The script refuses to reuse the auto-labelled ``dataset_indoor`` boxes: those
labels put shoes/hands/legs in the "person" class and are not safe to train.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import shutil
import sys
import urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from image_utils import imread, imwrite

ROOT = Path(__file__).resolve().parents[3]
SHOE_SOURCE = ROOT / "dataset_shoes"
FOTOS = ROOT / "FOTOS"
COCO = ROOT / "work" / "coco"
OUT = ROOT / "dataset_robot"
CLASSES = {0: "person", 1: "shoe", 2: "backpack", 3: "chair"}
COCO_MAP = {1: 0, 27: 2, 62: 3}  # COCO annotation ids -> local ids (chair=62, not 56)
USER_VAL = {
    "zapatilla azulverde.png",
    "zapatilla guinda.png",
    "zapatillas azulmarinas.png",
    "mochila negra.png",
    "silla curcuma.png",
}
# Hand-checked boxes for user images with more than one object / strong crop.
USER_BOXES = {
    "pies con zapatos.png": [(10, 45, 140, 140), (290, 45, 408, 145)],
    "zapatillas azulmarinas.png": [(0, 150, 260, 355), (300, 30, 502, 255)],
    "zapatilla celestino.png": [(55, 10, 220, 135), (135, 95, 285, 240)],
    "zapatilla guinda.png": [(8, 30, 305, 258)],
}
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--coco-train", type=int, default=650, help="Unique COCO train images (union of classes)")
    parser.add_argument("--coco-val", type=int, default=220, help="Unique COCO val images")
    parser.add_argument("--fashion-train", type=int, default=400)
    parser.add_argument("--workers", type=int, default=16)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--keep", action="store_true", help="Do not wipe the output directory first")
    return parser.parse_args()


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def yolo_row(cls: int, box: tuple[float, float, float, float], width: int, height: int) -> str:
    x1, y1, x2, y2 = box
    x1, x2 = max(0.0, min(width, x1)), max(0.0, min(width, x2))
    y1, y2 = max(0.0, min(height, y1)), max(0.0, min(height, y2))
    xc, yc = (x1 + x2) / 2 / width, (y1 + y2) / 2 / height
    bw, bh = (x2 - x1) / width, (y2 - y1) / height
    return f"{cls} {xc:.6f} {yc:.6f} {bw:.6f} {bh:.6f}"


def write_split_file(out: Path, split: str, stem: str, image_path: Path, rows: list[str],
                     hashes: set[str], counts: Counter) -> bool:
    fingerprint = digest(image_path)
    if fingerprint in hashes:
        return False
    hashes.add(fingerprint)
    dest = out / "images" / split / f"{stem}{image_path.suffix.lower()}"
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(image_path, dest)
    label = out / "labels" / split / f"{stem}.txt"
    label.parent.mkdir(parents=True, exist_ok=True)
    label.write_text("\n".join(rows) + ("\n" if rows else ""), encoding="utf-8")
    for row in rows:
        counts[int(row.split()[0])] += 1
    return True


def add_fashionpedia(out: Path, hasshes: dict[str, set[str]], counts: dict[str, Counter], limit: int) -> None:
    for split in ("train", "val"):
        images = sorted((SHOE_SOURCE / "images" / split).glob("fashion_*"))
        if split == "train":
            images = images[:limit]
        for image_path in images:
            label_path = SHOE_SOURCE / "labels" / split / f"{image_path.stem}.txt"
            rows = []
            if label_path.is_file():
                for line in label_path.read_text(encoding="utf-8").splitlines():
                    parts = line.split()
                    if len(parts) == 5 and int(parts[0]) == 0:
                        rows.append("1 " + " ".join(parts[1:]))
            write_split_file(out, split, image_path.stem, image_path, rows, hasshes[split], counts[split])


def add_user(out: Path, hasshes: dict[str, set[str]], counts: dict[str, Counter], chair_model) -> None:
    preview = out / "user_preview"
    for image_path in sorted(p for p in FOTOS.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES):
        name = image_path.name
        image = imread(image_path)
        if image is None:
            print(f"[SKIP ilegible] {name}")
            continue
        height, width = image.shape[:2]
        split = "val" if name in USER_VAL else "train"
        rows: list[str] = []
        if name.lower().startswith(("zapat", "shoe", "pies", "calzado")):
            boxes = USER_BOXES.get(name, [(2, 2, width - 2, height - 2)])
            rows = [yolo_row(1, box, width, height) for box in boxes]
        elif name.lower().startswith("mochila"):
            rows = [yolo_row(2, (2, 2, width - 2, height - 2), width, height)]
        elif name.lower().startswith("silla"):
            result = chair_model.predict(image, imgsz=640, conf=0.25, classes=[56], verbose=False)[0]
            for box in result.boxes:
                x1, y1, x2, y2 = (float(v) for v in box.xyxy[0].tolist())
                if (x2 - x1) * (y2 - y1) / (width * height) >= 0.005:
                    rows.append(yolo_row(3, (x1, y1, x2, y2), width, height))
            if not rows:
                rows = [yolo_row(3, (2, 2, width - 2, height - 2), width, height)]
                print(f"[WARN] {name}: sin caja COCO de silla, se usa marco completo")
        elif name.lower().startswith("piernas"):
            rows = [yolo_row(0, (2, 2, width - 2, height - 2), width, height)]
        elif name.lower().startswith("manos"):
            rows = []  # hard negative: hands are not a navigation target
        else:
            print(f"[SKIP sin categoría] {name}")
            continue
        stem = "user_" + image_path.stem.replace(" ", "_").replace(".", "_")
        if write_split_file(out, split, stem, image_path, rows, hasshes[split], counts[split]):
            annotated = image.copy()
            for row in rows:
                _, xc, yc, bw, bh = (float(v) for v in row.split())
                x1, y1 = int((xc - bw / 2) * width), int((yc - bh / 2) * height)
                x2, y2 = int((xc + bw / 2) * width), int((yc + bh / 2) * height)
                cv2.rectangle(annotated, (x1, y1), (x2, y2), (0, 220, 0), 2)
            imwrite(preview / f"{stem}.jpg", annotated)
            print(f"[USER {split}] {name}: {len(rows)} cajas")


def load_coco_instances(path: Path) -> tuple[dict, dict, dict]:
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    images = {item["id"]: item for item in data["images"]}
    labels: dict[int, list[tuple[int, list[float]]]] = defaultdict(list)
    for annotation in data["annotations"]:
        coco_id = annotation["category_id"]
        if coco_id not in COCO_MAP or annotation.get("iscrowd", 0):
            continue
        bbox = annotation["bbox"]
        x, y, bw, bh = (float(v) for v in bbox)
        box_area = max(1.0, bw * bh)
        solidity = float(annotation.get("area", box_area)) / box_area
        local = COCO_MAP[coco_id]
        minimum = {0: 0.45, 2: 0.55, 3: 0.55}[local]
        aspect = bh / max(1.0, bw)
        center_x, center_y = (x + bw / 2), (y + bh / 2)
        image = images.get(annotation["image_id"])
        if image is None:
            continue
        if solidity < minimum:
            continue  # heavily occluded/ambiguous box
        if not (0.03 <= center_x / max(1, image["width"]) <= 0.97):
            continue
        if not (0.03 <= center_y / max(1, image["height"]) <= 0.97):
            continue
        if local == 0 and not 0.3 <= aspect <= 5.0:
            continue
        if local in (2, 3) and not 0.5 <= aspect <= 3.0:
            continue
        labels[annotation["image_id"]].append((local, bbox))
    return images, {item["id"]: item for item in data["categories"]}, labels


def select_coco(labels: dict[int, list[tuple[int, list[float]]]], images: dict, target: int,
                rng: random.Random, exclude: set[int] | None = None) -> list[int]:
    exclude = exclude or set()
    by_class: dict[int, list[int]] = defaultdict(list)
    for image_id, objects in labels.items():
        if image_id in exclude or image_id not in images or not 1 <= len(objects) <= 6:
            continue
        width, height = images[image_id]["width"], images[image_id]["height"]
        area_image = max(1, width * height)
        classes = {cls for cls, _ in objects}
        for cls in classes:
            if cls == 0:
                areas = [w * h / area_image for c, (x, y, w, h) in objects if c == 0]
                if max(areas, default=0) >= 0.04:
                    by_class[cls].append(image_id)
            else:
                areas = [w * h / area_image for c, (x, y, w, h) in objects if c == cls]
                if max(areas, default=0) >= 0.03:
                    by_class[cls].append(image_id)
    # Backpack/chair are rarer per image, so give them more image quota.
    quotas = {0: int(target * 0.30), 2: int(target * 0.38), 3: int(target * 0.32)}
    selected: set[int] = set()
    for cls, quota in quotas.items():
        candidates = list(dict.fromkeys(by_class.get(cls, [])))
        rng.shuffle(candidates)
        chosen = candidates[:quota]
        print(f"  COCO clase {CLASSES[cls]}: {len(candidates)} candidatas, {len(chosen)} elegidas")
        selected.update(chosen)
    # Fill the remaining budget with random candidates.
    remaining = target - len(selected)
    if remaining > 0:
        pool = [image_id for values in by_class.values() for image_id in values if image_id not in selected]
        rng.shuffle(pool)
        selected.update(pool[:remaining])
    return sorted(selected)


def download_coco(out: Path, images: dict, labels: dict, selected: list[int], split: str,
                  workers: int, hashes: set[str], counts: Counter, url_split: str | None = None) -> int:
    url_split = url_split or split
    dest_dir = out / "images" / split
    dest_dir.mkdir(parents=True, exist_ok=True)
    labels_dir = out / "labels" / split
    labels_dir.mkdir(parents=True, exist_ok=True)
    cache_dir = COCO / "images" / f"{url_split}2017"
    cache_dir.mkdir(parents=True, exist_ok=True)

    def worker(image_id: int):
        meta = images[image_id]
        file_name = meta["file_name"]
        cached = cache_dir / file_name
        if not cached.exists():
            url = f"http://images.cocodataset.org/{url_split}2017/{file_name}"
            request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            try:
                with urllib.request.urlopen(request, timeout=60) as response:
                    data = response.read()
                image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
                if image is None:
                    return None
                cached.write_bytes(data)
            except Exception:
                return None
        return image_id

    written = 0
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futures = [pool.submit(worker, image_id) for image_id in selected]
        for future in as_completed(futures):
            image_id = future.result()
            if image_id is None:
                continue
            meta = images[image_id]
            width, height = meta["width"], meta["height"]
            rows = []
            for cls, (x, y, w, h) in labels.get(image_id, []):
                rows.append(yolo_row(cls, (x, y, x + w, y + h), width, height))
            dest = dest_dir / f"coco_{image_id:012d}.jpg"
            cached = cache_dir / meta["file_name"]
            shutil.copy2(cached, dest)
            fingerprint = digest(dest)
            if fingerprint in hashes:
                continue
            hashes.add(fingerprint)
            (labels_dir / f"{dest.stem}.txt").write_text("\n".join(rows) + ("\n" if rows else ""), encoding="utf-8")
            for row in rows:
                counts[int(row.split()[0])] += 1
            written += 1
            if written % 50 == 0:
                print(f"  [{split}] descargadas {written}/{len(selected)}", flush=True)
    return written


def main() -> int:
    args = parse_args()
    out = args.out.expanduser().resolve()
    readme = out / "README.md"
    readme_text = readme.read_text(encoding="utf-8") if readme.is_file() else ""
    if out.exists() and not args.keep:
        print(f"Limpiando dataset anterior: {out}")
        shutil.rmtree(out)
    for split in ("train", "val"):
        (out / "images" / split).mkdir(parents=True, exist_ok=True)
        (out / "labels" / split).mkdir(parents=True, exist_ok=True)
    (out / "user_preview").mkdir(parents=True, exist_ok=True)

    from ultralytics import YOLO

    chair_model = YOLO(str(ROOT / "yolo11n.pt"))
    hashes = {"train": set(), "val": set()}
    counts = {"train": Counter(), "val": Counter()}
    print("== Fashionpedia shoes ==")
    add_fashionpedia(out, hashes, counts, args.fashion_train)
    print("== FOTOS del usuario ==")
    add_user(out, hashes, counts, chair_model)

    rng = random.Random(args.seed)
    print("== COCO train2017 (train/val propios) ==")
    images, _, labels = load_coco_instances(COCO / "annotations" / "instances_train2017.json")
    selected_train = select_coco(labels, images, args.coco_train, rng)
    print(f"  train único seleccionado: {len(selected_train)}")
    written = download_coco(out, images, labels, selected_train, "train", args.workers,
                            hashes["train"], counts["train"], url_split="train")
    print(f"  train descargado y etiquetado: {written}")

    selected_val = select_coco(labels, images, args.coco_val, rng, exclude=set(selected_train))
    print(f"  val único seleccionado: {len(selected_val)}")
    written = download_coco(out, images, labels, selected_val, "val", args.workers,
                            hashes["val"], counts["val"], url_split="train")
    print(f"  val descargado y etiquetado: {written}")

    (out / "data.yaml").write_text(
        "# Robot vision: personas, zapatos, mochilas y sillas\n"
        "path: .\n"
        "train: images/train\n"
        "val: images/val\n"
        "nc: 4\n"
        "names:\n"
        "  0: person\n"
        "  1: shoe\n"
        "  2: backpack\n"
        "  3: chair\n",
        encoding="utf-8",
    )
    summary = {
        "classes": CLASSES,
        "train_images": len(list((out / "images/train").glob("*"))),
        "val_images": len(list((out / "images/val").glob("*"))),
        "train_instances": {CLASSES[k]: v for k, v in sorted(counts["train"].items())},
        "val_instances": {CLASSES[k]: v for k, v in sorted(counts["val"].items())},
        "notes": "Fashionpedia + FOTOS + COCO 2017. dataset_indoor auto-labels are intentionally NOT used.",
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    if readme_text:
        readme.write_text(readme_text, encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
