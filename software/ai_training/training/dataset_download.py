#!/usr/bin/env python3
"""Selective public dataset downloader (COCO 2017 indoor subset, Open Images shoe, YOLO zip)."""

from __future__ import annotations

import argparse
import csv
import json
import zipfile
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set, Tuple

import requests
from tqdm import tqdm

from dataset_ingest import ingest_coco, ingest_yolo
from dataset_schema import (
    ensure_yolo_dirs,
    load_class_schema,
    normalize_class_name,
    transfer_file,
    write_data_yaml,
)

COCO_ANNOTATIONS_URL = "http://images.cocodataset.org/annotations/annotations_trainval2017.zip"
OPENIMAGES_CLASSES_URL = "https://storage.googleapis.com/openimages/v5/class-descriptions-boxable.csv"
OPENIMAGES_BBOX_URLS = {
    "validation": "https://storage.googleapis.com/openimages/v5/validation-annotations-bbox.csv",
    "test": "https://storage.googleapis.com/openimages/v5/test-annotations-bbox.csv",
}
OPENIMAGES_SHOE_LABELS = {"Footwear", "Shoe", "Boot", "Sandal", "High heels"}
OPENIMAGES_PRESETS: Dict[str, Set[str]] = {
    "shoe": OPENIMAGES_SHOE_LABELS,
    "leg": {"Human leg"},
    "hand": {"Human hand"},
}


def download_file(
    url: str,
    dst: Path,
    session: Optional[requests.Session] = None,
    timeout: int = 30,
    show_progress: bool = False,
) -> Path:
    """Download URL to dst atomically, skipping if already present and non-empty."""
    if dst.is_file() and dst.stat().st_size > 0:
        return dst
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_suffix(dst.suffix + ".part")
    client = session or requests
    with client.get(url, stream=True, timeout=timeout) as resp:
        resp.raise_for_status()
        total = int(resp.headers.get("content-length", 0))
        bar = tqdm(total=total, unit="B", unit_scale=True, desc=dst.name, disable=not show_progress)
        with open(tmp, "wb") as f:
            for chunk in resp.iter_content(chunk_size=1024 * 64):
                if chunk:
                    f.write(chunk)
                    bar.update(len(chunk))
        bar.close()
    tmp.replace(dst)
    return dst


def _download_many(jobs: List[Tuple[str, Path]], workers: int = 8, desc: str = "Downloading") -> Tuple[int, int]:
    """Download `(url, dst)` pairs concurrently and return `(ok_count, fail_count)`."""
    if not jobs:
        return 0, 0
    ok_count = 0
    fail_count = 0
    sess = requests.Session()
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futures = {pool.submit(download_file, url, dst, sess, 25, False): dst for url, dst in jobs}
        for fut in tqdm(as_completed(futures), total=len(futures), desc=desc, unit="img"):
            try:
                fut.result()
                ok_count += 1
            except Exception:
                fail_count += 1
    sess.close()
    return ok_count, fail_count


def select_coco_entries(
    coco_json: Path,
    schema: dict,
    max_per_class: Optional[int] = 1200,
    bg_limit: int = 150,
    min_box_area: float = 0.001,
) -> Tuple[List[dict], Set[int]]:
    """Filter COCO JSON to canonical indoor classes before downloading image binaries."""
    with open(coco_json, "r", encoding="utf-8") as f:
        coco = json.load(f)

    coco_cat_to_canon: Dict[int, int] = {}
    name_to_id = {v: k for k, v in schema["names"].items()}
    for cat in coco.get("categories", []):
        cid = int(cat["id"])
        if cid in schema["coco_id_to_canonical"]:
            coco_cat_to_canon[cid] = schema["coco_id_to_canonical"][cid]
        else:
            cname = normalize_class_name(cat.get("name", ""), schema)
            if cname is not None:
                coco_cat_to_canon[cid] = name_to_id[cname]

    images_by_id = {int(img["id"]): img for img in coco.get("images", [])}
    img_classes: Dict[int, Set[int]] = defaultdict(set)
    class_freq: Counter = Counter()

    for ann in coco.get("annotations", []):
        if ann.get("iscrowd", 0):
            continue
        canon_cls = coco_cat_to_canon.get(int(ann["category_id"]))
        if canon_cls is None:
            continue
        img_meta = images_by_id.get(int(ann["image_id"]))
        if not img_meta:
            continue
        iw, ih = float(img_meta["width"]), float(img_meta["height"])
        _, _, bw, bh = [float(v) for v in ann["bbox"]]
        if iw <= 0 or ih <= 0 or bw <= 0 or bh <= 0:
            continue
        if (bw * bh) / (iw * ih) < min_box_area:
            continue
        img_classes[int(ann["image_id"])].add(canon_cls)
        class_freq[canon_cls] += 1

    pos_ids = sorted(
        img_classes.keys(),
        key=lambda iid: min(class_freq[c] for c in img_classes[iid]),
    )
    selected_imgs: List[dict] = []
    selected_ids: Set[int] = set()
    per_class_imgs: Counter = Counter()

    for iid in pos_ids:
        classes = img_classes[iid]
        if max_per_class is not None and all(per_class_imgs[c] >= max_per_class for c in classes):
            continue
        selected_imgs.append(images_by_id[iid])
        selected_ids.add(iid)
        for c in classes:
            per_class_imgs[c] += 1

    if bg_limit > 0:
        added_bg = 0
        for iid, img_meta in images_by_id.items():
            if added_bg >= bg_limit:
                break
            if iid in img_classes:
                continue
            selected_imgs.append(img_meta)
            selected_ids.add(iid)
            added_bg += 1

    return selected_imgs, selected_ids


def download_coco_selective(
    raw_dir: Path,
    out_dir: Path,
    schema: dict,
    splits: Iterable[str] = ("train", "val"),
    max_per_class: int = 1200,
    bg_limit: int = 150,
    workers: int = 8,
    link_mode: str = "copy",
) -> dict:
    """Download COCO 2017 annotations, fetch only target indoor images, and curate."""
    ann_zip = raw_dir / "annotations_trainval2017.zip"
    ann_dir = raw_dir / "annotations"
    if not (ann_dir / "instances_train2017.json").is_file():
        download_file(COCO_ANNOTATIONS_URL, ann_zip, show_progress=True)
        with zipfile.ZipFile(ann_zip, "r") as zf:
            zf.extractall(raw_dir)

    reports = {}
    for split in splits:
        coco_split = "train2017" if split == "train" else "val2017"
        json_path = ann_dir / f"instances_{coco_split}.json"
        if not json_path.is_file():
            continue
        cap = max_per_class if split == "train" else max(100, max_per_class // 5)
        bg = bg_limit if split == "train" else max(20, bg_limit // 5)
        entries, _ = select_coco_entries(json_path, schema, max_per_class=cap, bg_limit=bg)

        img_cache = raw_dir / coco_split
        jobs = []
        for entry in entries:
            url = entry.get("coco_url") or f"http://images.cocodataset.org/{coco_split}/{entry['file_name']}"
            jobs.append((url, img_cache / entry["file_name"]))

        ok_dl, fail_dl = _download_many(jobs, workers=workers, desc=f"COCO {coco_split}")
        curate_report = ingest_coco(
            json_path, img_cache, out_dir, schema,
            split=split, max_per_class=cap, bg_limit=bg, link_mode=link_mode,
        )
        curate_report["downloaded_images"] = ok_dl
        curate_report["failed_downloads"] = fail_dl
        reports[split] = curate_report

    return {"source": "coco_selective", "splits": reports}


def parse_openimages_boxes(
    classes_csv: Path,
    bbox_csv: Path,
    target_class_id: int,
    target_labels: Set[str],
    min_box_area: float = 0.0008,
) -> Dict[str, List[Tuple[int, float, float, float, float]]]:
    """Extract normalized YOLO boxes for target Open Images labels keyed by ImageID."""
    target_mids: Set[str] = set()
    with open(classes_csv, "r", encoding="utf-8") as f:
        reader = csv.reader(f)
        for row in reader:
            if len(row) >= 2 and row[1].strip() in target_labels:
                target_mids.add(row[0].strip())

    boxes_by_id: Dict[str, List[Tuple[int, float, float, float, float]]] = defaultdict(list)
    with open(bbox_csv, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if row.get("LabelName") not in target_mids:
                continue
            if row.get("IsGroupOf") == "1" or row.get("IsDepiction") == "1":
                continue
            xmin, xmax = float(row["XMin"]), float(row["XMax"])
            ymin, ymax = float(row["YMin"]), float(row["YMax"])
            bw = xmax - xmin
            bh = ymax - ymin
            if bw <= 0 or bh <= 0 or (bw * bh) < min_box_area:
                continue
            xc = max(0.0, min(1.0, (xmin + xmax) * 0.5))
            yc = max(0.0, min(1.0, (ymin + ymax) * 0.5))
            boxes_by_id[row["ImageID"].strip()].append((target_class_id, xc, yc, min(1.0, bw), min(1.0, bh)))
    return boxes_by_id


def parse_openimages_shoe_boxes(
    classes_csv: Path,
    bbox_csv: Path,
    target_class_id: int,
    target_labels: Set[str] = OPENIMAGES_SHOE_LABELS,
    min_box_area: float = 0.0008,
) -> Dict[str, List[Tuple[int, float, float, float, float]]]:
    """Backward-compatible helper for Open Images shoe annotations."""
    return parse_openimages_boxes(
        classes_csv, bbox_csv, target_class_id, target_labels=target_labels, min_box_area=min_box_area
    )


def download_openimages_class(
    target_class: str,
    raw_dir: Path,
    out_dir: Path,
    schema: dict,
    max_images: int = 1200,
    workers: int = 8,
    link_mode: str = "copy",
    csv_cache_dir: Optional[Path] = None,
) -> dict:
    """Download Open Images validation+test subset for one canonical class (shoe, leg, hand)."""
    if target_class not in OPENIMAGES_PRESETS:
        raise ValueError(f"Unsupported Open Images preset '{target_class}'. Choose from: {sorted(OPENIMAGES_PRESETS)}")

    name_to_id = {v: k for k, v in schema["names"].items()}
    if target_class not in name_to_id:
        raise ValueError(f"Target class '{target_class}' missing from canonical schema")
    target_id = name_to_id[target_class]
    target_labels = OPENIMAGES_PRESETS[target_class]

    csv_dir = csv_cache_dir or raw_dir
    classes_csv = csv_dir / "class-descriptions-boxable.csv"
    download_file(OPENIMAGES_CLASSES_URL, classes_csv, show_progress=True)

    split_targets = [
        ("validation", "train", int(round(max_images * 0.85))),
        ("test", "val", max(50, max_images - int(round(max_images * 0.85)))),
    ]
    ensure_yolo_dirs(out_dir, splits=("train", "val"))

    total_saved = 0
    total_boxes = 0
    per_split_counts: Dict[str, int] = {}

    for oi_split, yolo_split, limit in split_targets:
        bbox_csv = csv_dir / f"{oi_split}-annotations-bbox.csv"
        download_file(OPENIMAGES_BBOX_URLS[oi_split], bbox_csv, show_progress=True)
        boxes_by_id = parse_openimages_boxes(
            classes_csv, bbox_csv, target_class_id=target_id, target_labels=target_labels
        )

        selected_ids = sorted(boxes_by_id.keys())[:limit]
        img_cache = csv_dir / "images" / oi_split
        jobs = [
            (f"https://s3.amazonaws.com/open-images-dataset/{oi_split}/{iid}.jpg", img_cache / f"{iid}.jpg")
            for iid in selected_ids
        ]
        _download_many(jobs, workers=workers, desc=f"OpenImages {oi_split} ({target_class})")

        saved_here = 0
        for iid in selected_ids:
            src_img = img_cache / f"{iid}.jpg"
            if not src_img.is_file() or src_img.stat().st_size == 0:
                continue
            stem = f"oi_{target_class}_{oi_split}__{iid}"
            dst_img = out_dir / "images" / yolo_split / f"{stem}.jpg"
            dst_lbl = out_dir / "labels" / yolo_split / f"{stem}.txt"
            transfer_file(src_img, dst_img, mode=link_mode)
            with open(dst_lbl, "w", encoding="utf-8") as f:
                for cls_id, xc, yc, bw, bh in boxes_by_id[iid]:
                    f.write(f"{cls_id} {xc:.6f} {yc:.6f} {bw:.6f} {bh:.6f}\n")
                    total_boxes += 1
            saved_here += 1
            total_saved += 1
        per_split_counts[yolo_split] = saved_here

    write_data_yaml(out_dir, schema["names"], has_test=False)
    meta = {
        "format": "openimages",
        "source_type": "public",
        "class": target_class,
        "saved_images": total_saved,
        "images_per_split": per_split_counts,
        "boxes_per_class": {target_class: total_boxes},
    }
    if target_class == "shoe":
        meta["boxes_shoe"] = total_boxes
    (out_dir / "ingest_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


def download_openimages_shoe(
    raw_dir: Path,
    out_dir: Path,
    schema: dict,
    max_images: int = 1200,
    workers: int = 8,
    link_mode: str = "copy",
) -> dict:
    """Download Open Images Footwear/Shoe validation+test subset into 11:shoe."""
    return download_openimages_class(
        target_class="shoe",
        raw_dir=raw_dir,
        out_dir=out_dir,
        schema=schema,
        max_images=max_images,
        workers=workers,
        link_mode=link_mode,
    )


def _safe_extract_zip(zip_path: Path, target_dir: Path) -> None:
    target_resolved = target_dir.resolve()
    target_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "r") as zf:
        for member in zf.infolist():
            dest = (target_dir / member.filename).resolve()
            if not dest.is_relative_to(target_resolved):
                raise ValueError(f"Unsafe zip entry path: {member.filename}")
        zf.extractall(target_dir)


def download_yolo_zip(
    zip_source: str,
    raw_dir: Path,
    out_dir: Path,
    schema: dict,
    tag: str = "external_zip",
    source_type: str = "public",
    link_mode: str = "copy",
) -> dict:
    """Download or open a local YOLO/Roboflow zip archive and curate it into canonical format."""
    if zip_source.startswith(("http://", "https://")):
        zip_path = raw_dir / f"{tag}.zip"
        download_file(zip_source, zip_path, show_progress=True)
    else:
        zip_path = Path(zip_source)
        if not zip_path.is_file():
            raise FileNotFoundError(f"YOLO zip archive not found: {zip_path}")

    extract_dir = raw_dir / tag
    _safe_extract_zip(zip_path, extract_dir)
    yamls = sorted(extract_dir.rglob("data.yaml"))
    if not yamls:
        raise FileNotFoundError(f"No data.yaml found inside extracted archive: {zip_path}")
    return ingest_yolo(yamls[0], out_dir, schema, source_tag=tag, source_type=source_type, link_mode=link_mode)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Download and curate public datasets selectively for PC training")
    sub = parser.add_subparsers(dest="command", required=True)

    p_coco = sub.add_parser("coco-selective", help="Download COCO 2017 annotations + target indoor images only")
    p_coco.add_argument("--raw-dir", type=Path, default=Path("datasets/raw/public/coco_2017"))
    p_coco.add_argument("--output", type=Path, default=Path("datasets/curated/coco_indoor"))
    p_coco.add_argument("--max-per-class", type=int, default=1200)
    p_coco.add_argument("--bg-limit", type=int, default=150)
    p_coco.add_argument("--workers", type=int, default=8)
    p_coco.add_argument("--link-mode", choices=["copy", "hardlink"], default="copy")
    p_coco.add_argument("--schema", type=Path, default=None)

    p_oi = sub.add_parser("openimages-shoe", help="Download Open Images Footwear/Shoe subset into 11:shoe")
    p_oi.add_argument("--raw-dir", type=Path, default=Path("datasets/raw/public/openimages_shoe"))
    p_oi.add_argument("--output", type=Path, default=Path("datasets/curated/openimages_shoe"))
    p_oi.add_argument("--max-images", type=int, default=1200)
    p_oi.add_argument("--workers", type=int, default=8)
    p_oi.add_argument("--link-mode", choices=["copy", "hardlink"], default="copy")
    p_oi.add_argument("--schema", type=Path, default=None)

    p_oic = sub.add_parser("openimages-class", help="Download Open Images subset for shoe, leg, or hand")
    p_oic.add_argument("--target-class", choices=sorted(OPENIMAGES_PRESETS.keys()), required=True)
    p_oic.add_argument("--raw-dir", type=Path, default=Path("datasets/raw/public/openimages_shoe"))
    p_oic.add_argument("--output", type=Path, default=None)
    p_oic.add_argument("--max-images", type=int, default=1200)
    p_oic.add_argument("--workers", type=int, default=8)
    p_oic.add_argument("--link-mode", choices=["copy", "hardlink"], default="copy")
    p_oic.add_argument("--schema", type=Path, default=None)

    p_zip = sub.add_parser("yolo-zip", help="Download/extract a Roboflow or YOLO .zip export and remap")
    p_zip.add_argument("--source", type=str, required=True, help="HTTP URL or local path to .zip")
    p_zip.add_argument("--tag", type=str, default="external_zip")
    p_zip.add_argument("--raw-dir", type=Path, default=Path("datasets/raw/public"))
    p_zip.add_argument("--output", type=Path, default=None)
    p_zip.add_argument("--source-type", choices=["public", "robot"], default="public")
    p_zip.add_argument("--link-mode", choices=["copy", "hardlink"], default="copy")
    p_zip.add_argument("--schema", type=Path, default=None)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    schema = load_class_schema(args.schema)

    if args.command == "coco-selective":
        report = download_coco_selective(
            args.raw_dir, args.output, schema,
            max_per_class=args.max_per_class, bg_limit=args.bg_limit,
            workers=args.workers, link_mode=args.link_mode,
        )
    elif args.command == "openimages-shoe":
        report = download_openimages_shoe(
            args.raw_dir, args.output, schema,
            max_images=args.max_images, workers=args.workers, link_mode=args.link_mode,
        )
    elif args.command == "openimages-class":
        out_dir = args.output or Path(f"datasets/curated/openimages_{args.target_class}")
        report = download_openimages_class(
            args.target_class, args.raw_dir, out_dir, schema,
            max_images=args.max_images, workers=args.workers, link_mode=args.link_mode,
            csv_cache_dir=args.raw_dir,
        )
    else:
        out_dir = args.output or Path("datasets/curated") / args.tag
        report = download_yolo_zip(
            args.source, args.raw_dir, out_dir, schema,
            tag=args.tag, source_type=args.source_type, link_mode=args.link_mode,
        )
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
