#!/usr/bin/env python3
"""Ingest and remap public (COCO/YOLO/Roboflow) and robot datasets into curated canonical format."""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import cv2
import yaml

from dataset_schema import (
    IMAGE_EXTENSIONS,
    ensure_yolo_dirs,
    load_class_schema,
    load_teacher_model,
    normalize_class_name,
    parse_yolo_split_dirs,
    resolve_source_class_map,
    transfer_file,
    write_data_yaml,
)


def _clip_yolo_box(xc: float, yc: float, w: float, h: float) -> Optional[Tuple[float, float, float, float]]:
    """Validate and clamp normalized YOLO box coordinates."""
    if w <= 0.0 or h <= 0.0:
        return None
    x1 = max(0.0, min(1.0, xc - w * 0.5))
    y1 = max(0.0, min(1.0, yc - h * 0.5))
    x2 = max(0.0, min(1.0, xc + w * 0.5))
    y2 = max(0.0, min(1.0, yc + h * 0.5))
    nw = x2 - x1
    nh = y2 - y1
    if nw <= 0.0 or nh <= 0.0:
        return None
    return (0.5 * (x1 + x2), 0.5 * (y1 + y2), nw, nh)


def ingest_coco(
    coco_json: Path,
    images_dir: Path,
    out_dir: Path,
    schema: dict,
    split: str = "train",
    max_per_class: Optional[int] = None,
    bg_limit: int = 0,
    min_box_area: float = 0.001,
    link_mode: str = "copy",
) -> dict:
    """Convert a COCO JSON split to curated canonical YOLO format with class caps."""
    with open(coco_json, "r", encoding="utf-8") as f:
        coco = json.load(f)

    coco_cat_to_canon: Dict[int, int] = {}
    name_to_id = {v: k for k, v in schema["names"].items()}
    for cat in coco.get("categories", []):
        cid = int(cat["id"])
        if cid in schema["coco_id_to_canonical"]:
            coco_cat_to_canon[cid] = schema["coco_id_to_canonical"][cid]
        else:
            canon_name = normalize_class_name(cat.get("name", ""), schema)
            if canon_name is not None:
                coco_cat_to_canon[cid] = name_to_id[canon_name]

    images_by_id = {int(img["id"]): img for img in coco.get("images", [])}
    anns_by_img: Dict[int, List[Tuple[int, float, float, float, float]]] = defaultdict(list)

    for ann in coco.get("annotations", []):
        if ann.get("iscrowd", 0):
            continue
        canon_cls = coco_cat_to_canon.get(int(ann["category_id"]))
        if canon_cls is None:
            continue
        img_meta = images_by_id.get(int(ann["image_id"]))
        if not img_meta:
            continue
        iw = float(img_meta["width"])
        ih = float(img_meta["height"])
        if iw <= 0 or ih <= 0:
            continue
        bx, by, bw, bh = [float(v) for v in ann["bbox"]]
        if bw <= 0 or bh <= 0:
            continue
        xc = (bx + bw * 0.5) / iw
        yc = (by + bh * 0.5) / ih
        nw = bw / iw
        nh = bh / ih
        clipped = _clip_yolo_box(xc, yc, nw, nh)
        if clipped is None or (clipped[2] * clipped[3]) < min_box_area:
            continue
        anns_by_img[int(ann["image_id"])].append((canon_cls, *clipped))

    pos_img_ids = [img_id for img_id, boxes in anns_by_img.items() if boxes]
    # Prioritize images containing rarer target classes so common classes do not dominate caps.
    class_freq = Counter(cls_id for boxes in anns_by_img.values() for cls_id, *_ in boxes)
    pos_img_ids.sort(
        key=lambda iid: min(class_freq[b[0]] for b in anns_by_img[iid])
    )

    ensure_yolo_dirs(out_dir, splits=(split,))
    per_class_imgs: Counter = Counter()
    per_class_boxes: Counter = Counter()
    saved_pos = 0
    saved_bg = 0
    missing_files = 0

    for img_id in pos_img_ids:
        boxes = anns_by_img[img_id]
        img_classes = {b[0] for b in boxes}
        if max_per_class is not None and all(per_class_imgs[c] >= max_per_class for c in img_classes):
            continue
        src_img = images_dir / images_by_id[img_id]["file_name"]
        if not src_img.is_file():
            missing_files += 1
            continue
        stem = f"coco_{split}__{src_img.stem}"
        dst_img = out_dir / "images" / split / f"{stem}{src_img.suffix.lower()}"
        dst_lbl = out_dir / "labels" / split / f"{stem}.txt"
        transfer_file(src_img, dst_img, mode=link_mode)
        with open(dst_lbl, "w", encoding="utf-8") as f:
            for cls_id, xc, yc, nw, nh in boxes:
                f.write(f"{cls_id} {xc:.6f} {yc:.6f} {nw:.6f} {nh:.6f}\n")
                per_class_boxes[cls_id] += 1
        for c in img_classes:
            per_class_imgs[c] += 1
        saved_pos += 1

    if bg_limit > 0:
        for img_id, img_meta in images_by_id.items():
            if saved_bg >= bg_limit:
                break
            if img_id in anns_by_img:
                continue
            src_img = images_dir / img_meta["file_name"]
            if not src_img.is_file():
                continue
            stem = f"coco_{split}__bg_{src_img.stem}"
            dst_img = out_dir / "images" / split / f"{stem}{src_img.suffix.lower()}"
            dst_lbl = out_dir / "labels" / split / f"{stem}.txt"
            transfer_file(src_img, dst_img, mode=link_mode)
            dst_lbl.write_text("", encoding="utf-8")
            saved_bg += 1

    write_data_yaml(out_dir, schema["names"], has_test=(split == "test"))
    meta = {
        "format": "coco",
        "source_type": "public",
        "split": split,
        "saved_positive_images": saved_pos,
        "saved_background_images": saved_bg,
        "missing_files": missing_files,
        "boxes_per_class": {schema["names"][k]: v for k, v in sorted(per_class_boxes.items())},
    }
    (out_dir / f"ingest_{split}_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    combined_boxes: Counter = Counter()
    for mpath in sorted(out_dir.glob("ingest_*_meta.json")):
        mdata = json.loads(mpath.read_text(encoding="utf-8"))
        for cname, cnt in (mdata.get("boxes_per_class") or {}).items():
            combined_boxes[cname] += int(cnt)
    (out_dir / "ingest_meta.json").write_text(
        json.dumps({"format": "coco", "source_type": "public", "boxes_per_class": dict(sorted(combined_boxes.items()))}, indent=2),
        encoding="utf-8",
    )
    return meta


def ingest_yolo(
    source_yaml: Path,
    out_dir: Path,
    schema: dict,
    source_tag: str = "external",
    source_type: str = "public",
    min_box_area: float = 0.0005,
    strict_classes: bool = False,
    link_mode: str = "copy",
) -> dict:
    """Import an external YOLO/Roboflow dataset and remap labels to canonical IDs."""
    with open(source_yaml, "r", encoding="utf-8") as f:
        src_cfg = yaml.safe_load(f)

    raw_path = src_cfg.get("path")
    base_dir = source_yaml.parent if not raw_path else (
        Path(raw_path) if Path(raw_path).is_absolute() else (source_yaml.parent / raw_path).resolve()
    )
    if not base_dir.exists():
        base_dir = source_yaml.parent

    class_map = resolve_source_class_map(src_cfg["names"], schema, strict=strict_classes)
    splits_written: List[str] = []
    total_saved = 0
    total_skipped_unmapped = 0
    per_class_boxes: Counter = Counter()

    for split in ("train", "val", "test"):
        split_val = src_cfg.get(split)
        if not split_val:
            continue
        src_img_dir, src_lbl_dir = parse_yolo_split_dirs(base_dir, str(split_val))
        if not src_img_dir.is_dir():
            continue

        ensure_yolo_dirs(out_dir, splits=(split,))
        splits_written.append(split)

        for img_path in sorted(src_img_dir.rglob("*")):
            if img_path.suffix.lower() not in IMAGE_EXTENSIONS:
                continue
            lbl_path = src_lbl_dir / f"{img_path.stem}.txt"
            if not lbl_path.is_file():
                continue

            raw_lines = [ln.strip() for ln in lbl_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
            remapped: List[Tuple[int, float, float, float, float]] = []
            for ln in raw_lines:
                parts = ln.split()
                if len(parts) < 5:
                    continue
                src_cls = int(float(parts[0]))
                canon_cls = class_map.get(src_cls)
                if canon_cls is None:
                    continue
                clipped = _clip_yolo_box(float(parts[1]), float(parts[2]), float(parts[3]), float(parts[4]))
                if clipped is None or (clipped[2] * clipped[3]) < min_box_area:
                    continue
                remapped.append((canon_cls, *clipped))

            # Skip images whose original objects all belonged to excluded classes.
            if raw_lines and not remapped:
                total_skipped_unmapped += 1
                continue

            session_prefix = f"{source_tag}_{split}"
            stem = img_path.stem if "__" in img_path.stem else f"{session_prefix}__{img_path.stem}"
            dst_img = out_dir / "images" / split / f"{stem}{img_path.suffix.lower()}"
            dst_lbl = out_dir / "labels" / split / f"{stem}.txt"
            transfer_file(img_path, dst_img, mode=link_mode)
            with open(dst_lbl, "w", encoding="utf-8") as f:
                for cls_id, xc, yc, nw, nh in remapped:
                    f.write(f"{cls_id} {xc:.6f} {yc:.6f} {nw:.6f} {nh:.6f}\n")
                    per_class_boxes[cls_id] += 1
            total_saved += 1

    write_data_yaml(out_dir, schema["names"], has_test=("test" in splits_written))
    meta = {
        "format": "yolo",
        "source_tag": source_tag,
        "source_type": source_type,
        "splits": splits_written,
        "saved_images": total_saved,
        "skipped_unmapped_only": total_skipped_unmapped,
        "boxes_per_class": {schema["names"][k]: v for k, v in sorted(per_class_boxes.items())},
    }
    (out_dir / "ingest_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


def autolabel_session(
    session_dir: Path,
    out_dir: Path,
    schema: dict,
    weights: str = "yolo11l.pt",
    conf: float = 0.50,
    split: str = "train",
    min_box_area: float = 0.001,
    keep_empty: bool = True,
    link_mode: str = "copy",
    open_vocab: bool = False,
) -> dict:
    """Run strong teacher auto-labeling (YOLO or open-vocab YOLOWorld) on a robot session."""
    img_root = session_dir / "images" if (session_dir / "images").is_dir() else session_dir
    session_id = session_dir.name
    session_meta_path = session_dir / "session_meta.json"
    if session_meta_path.is_file():
        session_meta = json.loads(session_meta_path.read_text(encoding="utf-8"))
        session_id = str(session_meta.get("session_id", session_id))

    model, use_open_vocab = load_teacher_model(weights, schema, open_vocab=open_vocab)

    class_map = resolve_source_class_map(model.names, schema, strict=False)
    if not class_map:
        raise ValueError(f"Teacher model {weights} has no overlapping classes with schema")

    ensure_yolo_dirs(out_dir, splits=(split,))
    target_src_ids = None if use_open_vocab else sorted(class_map.keys())
    per_class_boxes: Counter = Counter()
    saved_images = 0
    empty_images = 0

    for img_path in sorted(img_root.rglob("*")):
        if not img_path.is_file() or img_path.suffix.lower() not in IMAGE_EXTENSIONS:
            continue
        frame = cv2.imread(str(img_path))
        if frame is None:
            continue
        h, w = frame.shape[:2]
        predict_kwargs = {"conf": conf, "verbose": False}
        if target_src_ids is not None:
            predict_kwargs["classes"] = target_src_ids
        res = model.predict(frame, **predict_kwargs)[0]
        boxes: List[Tuple[int, float, float, float, float]] = []
        for box in res.boxes:
            src_cls = int(box.cls[0].item())
            canon_cls = class_map.get(src_cls)
            if canon_cls is None:
                continue
            x1, y1, x2, y2 = box.xyxy[0].tolist()
            xc = ((x1 + x2) * 0.5) / w
            yc = ((y1 + y2) * 0.5) / h
            nw = (x2 - x1) / w
            nh = (y2 - y1) / h
            clipped = _clip_yolo_box(xc, yc, nw, nh)
            if clipped is None or (clipped[2] * clipped[3]) < min_box_area:
                continue
            boxes.append((canon_cls, *clipped))

        if not boxes and not keep_empty:
            continue

        stem = img_path.stem if "__" in img_path.stem else f"{session_id}__{img_path.stem}"
        dst_img = out_dir / "images" / split / f"{stem}{img_path.suffix.lower()}"
        dst_lbl = out_dir / "labels" / split / f"{stem}.txt"
        transfer_file(img_path, dst_img, mode=link_mode)
        with open(dst_lbl, "w", encoding="utf-8") as f:
            for cls_id, xc, yc, nw, nh in boxes:
                f.write(f"{cls_id} {xc:.6f} {yc:.6f} {nw:.6f} {nh:.6f}\n")
                per_class_boxes[cls_id] += 1
        if not boxes:
            empty_images += 1
        saved_images += 1

    write_data_yaml(out_dir, schema["names"], has_test=False)
    meta = {
        "format": "autolabel-session",
        "source_type": "robot",
        "session_id": session_id,
        "weights": weights,
        "saved_images": saved_images,
        "empty_background_images": empty_images,
        "boxes_per_class": {schema["names"][k]: v for k, v in sorted(per_class_boxes.items())},
    }
    (out_dir / "ingest_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Ingest and remap external/robot datasets into canonical YOLO format")
    sub = parser.add_subparsers(dest="command", required=True)

    p_coco = sub.add_parser("coco", help="Import a COCO JSON split filtered to canonical classes")
    p_coco.add_argument("--json", type=Path, required=True, help="Path to instances_*.json")
    p_coco.add_argument("--images", type=Path, required=True, help="Path to COCO image directory")
    p_coco.add_argument("--output", type=Path, required=True, help="Curated output directory")
    p_coco.add_argument("--split", type=str, default="train", choices=["train", "val", "test"])
    p_coco.add_argument("--max-per-class", type=int, default=1500, help="Cap images per class (0 = unlimited)")
    p_coco.add_argument("--bg-limit", type=int, default=150, help="Max negative background images to include")
    p_coco.add_argument("--min-box-area", type=float, default=0.001)
    p_coco.add_argument("--link-mode", choices=["copy", "hardlink"], default="copy")
    p_coco.add_argument("--schema", type=Path, default=None)

    p_yolo = sub.add_parser("yolo", help="Import a YOLO/Roboflow dataset and remap classes")
    p_yolo.add_argument("--data-yaml", type=Path, required=True, help="Path to source data.yaml")
    p_yolo.add_argument("--output", type=Path, required=True, help="Curated output directory")
    p_yolo.add_argument("--tag", type=str, default="external", help="Source prefix tag")
    p_yolo.add_argument("--source-type", choices=["public", "robot"], default="public")
    p_yolo.add_argument("--min-box-area", type=float, default=0.0005)
    p_yolo.add_argument("--strict-classes", action="store_true")
    p_yolo.add_argument("--link-mode", choices=["copy", "hardlink"], default="copy")
    p_yolo.add_argument("--schema", type=Path, default=None)

    p_auto = sub.add_parser("autolabel", help="Offline teacher auto-labeling on a captured robot session")
    p_auto.add_argument("--session-dir", type=Path, required=True, help="Captured session folder")
    p_auto.add_argument("--output", type=Path, required=True, help="Curated output directory")
    p_auto.add_argument("--weights", type=str, default="yolo11l.pt")
    p_auto.add_argument("--conf", type=float, default=0.50)
    p_auto.add_argument("--split", type=str, default="train", choices=["train", "val", "test"])
    p_auto.add_argument("--drop-empty", action="store_true", help="Discard frames with 0 detections")
    p_auto.add_argument("--open-vocab", action="store_true", help="Use YOLOWorld open-vocabulary prompts (includes shoe)")
    p_auto.add_argument("--link-mode", choices=["copy", "hardlink"], default="copy")
    p_auto.add_argument("--schema", type=Path, default=None)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    schema = load_class_schema(args.schema)

    if args.command == "coco":
        cap = None if args.max_per_class <= 0 else args.max_per_class
        report = ingest_coco(
            args.json, args.images, args.output, schema,
            split=args.split, max_per_class=cap, bg_limit=args.bg_limit,
            min_box_area=args.min_box_area, link_mode=args.link_mode,
        )
    elif args.command == "yolo":
        report = ingest_yolo(
            args.data_yaml, args.output, schema,
            source_tag=args.tag, source_type=args.source_type,
            min_box_area=args.min_box_area, strict_classes=args.strict_classes,
            link_mode=args.link_mode,
        )
    else:
        report = autolabel_session(
            args.session_dir, args.output, schema,
            weights=args.weights, conf=args.conf, split=args.split,
            keep_empty=not args.drop_empty, link_mode=args.link_mode,
            open_vocab=args.open_vocab,
        )
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
