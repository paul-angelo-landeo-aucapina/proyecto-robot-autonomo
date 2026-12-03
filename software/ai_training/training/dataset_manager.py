#!/usr/bin/env python3
"""Audit YOLO datasets for quality/leakage and build balanced session-safe training sets."""

from __future__ import annotations

import argparse
import json
import random
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Set, Tuple

import cv2
import numpy as np
import yaml

from dataset_schema import (
    IMAGE_EXTENSIONS,
    compute_dhash,
    ensure_yolo_dirs,
    extract_session_id,
    load_class_schema,
    parse_yolo_split_dirs,
    transfer_file,
    write_data_yaml,
)


@dataclass
class SampleRecord:
    image_path: Path
    label_path: Path
    split_origin: str
    session_id: str
    source_type: str
    classes: Set[int]


@dataclass
class SourceSpec:
    path: Path
    repeat: int = 1
    max_per_class: Optional[int] = None
    source_type: Optional[str] = None


def parse_source_spec(raw: str) -> SourceSpec:
    """Parse `<path>[:repeat[:max_per_class]]` CLI source descriptors."""
    parts = raw.split(":")
    path = Path(parts[0])
    repeat = int(parts[1]) if len(parts) > 1 and parts[1] else 1
    cap = int(parts[2]) if len(parts) > 2 and parts[2] else None
    if repeat < 1:
        raise ValueError(f"Repeat factor must be >= 1, got {repeat}")
    return SourceSpec(path=path, repeat=repeat, max_per_class=cap)


def _render_audit_preview(samples: List[Tuple[Path, List[Tuple[int, float, float, float, float]]]],
                          names: Dict[int, str], out_path: Path, tile_size: int = 256) -> None:
    """Create a 4xN visual montage with bounding boxes for quick human review."""
    if not samples:
        return
    cols = min(4, len(samples))
    rows = (len(samples) + cols - 1) // cols
    canvas = np.full((rows * tile_size, cols * tile_size, 3), 24, dtype=np.uint8)

    for idx, (img_path, boxes) in enumerate(samples):
        img = cv2.imread(str(img_path))
        if img is None:
            continue
        tile = cv2.resize(img, (tile_size, tile_size), interpolation=cv2.INTER_AREA)
        for cls_id, xc, yc, bw, bh in boxes:
            x1 = int(round((xc - bw * 0.5) * tile_size))
            y1 = int(round((yc - bh * 0.5) * tile_size))
            x2 = int(round((xc + bw * 0.5) * tile_size))
            y2 = int(round((yc + bh * 0.5) * tile_size))
            color = ((cls_id * 67 + 40) % 255, (cls_id * 131 + 90) % 255, (cls_id * 197 + 60) % 255)
            cv2.rectangle(tile, (x1, y1), (x2, y2), color, 2)
            label = names.get(cls_id, str(cls_id))
            cv2.putText(tile, label, (max(2, x1), max(14, y1 - 4)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.42, color, 1, cv2.LINE_AA)
        r, c = divmod(idx, cols)
        canvas[r * tile_size:(r + 1) * tile_size, c * tile_size:(c + 1) * tile_size] = tile

    out_path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out_path), canvas)


def audit_dataset(
    data_dir: Path,
    preview_path: Optional[Path] = None,
    preview_count: int = 16,
    tiny_box_area: float = 0.0005,
) -> dict:
    """Audit image integrity, label geometry, class balance, and cross-split dHash leakage."""
    yaml_path = data_dir / "data.yaml"
    if not yaml_path.is_file():
        raise FileNotFoundError(f"Missing data.yaml in {data_dir}")

    cfg = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
    raw_names = cfg.get("names", {})
    names = dict(enumerate(raw_names)) if isinstance(raw_names, list) else {int(k): v for k, v in raw_names.items()}
    nc = int(cfg.get("nc", len(names)))

    split_stats: Dict[str, dict] = {}
    hash_locations: Dict[int, List[Tuple[str, str]]] = defaultdict(list)
    preview_candidates: List[Tuple[Path, List[Tuple[int, float, float, float, float]]]] = []

    for split in ("train", "val", "test"):
        split_val = cfg.get(split)
        if not split_val:
            continue
        img_dir, lbl_dir = parse_yolo_split_dirs(data_dir, str(split_val))
        if not img_dir.is_dir():
            continue

        images = {
            p.stem: p for p in sorted(img_dir.rglob("*"))
            if p.suffix.lower() in IMAGE_EXTENSIONS
        }
        labels = {
            p.stem: p for p in sorted(lbl_dir.rglob("*.txt"))
        } if lbl_dir.is_dir() else {}

        missing_labels = sorted(set(images.keys()) - set(labels.keys()))
        orphan_labels = sorted(set(labels.keys()) - set(images.keys()))
        corrupt_images: List[str] = []
        invalid_lines: List[str] = []
        tiny_boxes = 0
        background_images = 0
        class_counts: Counter = Counter()

        for stem, img_path in images.items():
            dhash = compute_dhash(img_path)
            if dhash is None:
                corrupt_images.append(img_path.name)
                continue
            hash_locations[dhash].append((split, img_path.name))

            lbl_path = labels.get(stem)
            if lbl_path is None:
                continue
            lines = [ln.strip() for ln in lbl_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
            if not lines:
                background_images += 1
                continue

            parsed_boxes: List[Tuple[int, float, float, float, float]] = []
            for idx, ln in enumerate(lines, start=1):
                parts = ln.split()
                if len(parts) != 5:
                    invalid_lines.append(f"{lbl_path.name}:{idx} bad_cols")
                    continue
                try:
                    cls_id = int(parts[0])
                    xc, yc, bw, bh = [float(v) for v in parts[1:]]
                except ValueError:
                    invalid_lines.append(f"{lbl_path.name}:{idx} non_numeric")
                    continue
                if not (0 <= cls_id < nc):
                    invalid_lines.append(f"{lbl_path.name}:{idx} class_oob={cls_id}")
                    continue
                if not (0.0 <= xc <= 1.0 and 0.0 <= yc <= 1.0 and 0.0 < bw <= 1.0 and 0.0 < bh <= 1.0):
                    invalid_lines.append(f"{lbl_path.name}:{idx} coords_oob")
                    continue
                if (bw * bh) < tiny_box_area:
                    tiny_boxes += 1
                class_counts[cls_id] += 1
                parsed_boxes.append((cls_id, xc, yc, bw, bh))

            if parsed_boxes and len(preview_candidates) < preview_count:
                preview_candidates.append((img_path, parsed_boxes))

        split_stats[split] = {
            "images": len(images),
            "labels": len(labels),
            "background_images": background_images,
            "missing_labels": missing_labels,
            "orphan_labels": orphan_labels,
            "corrupt_images": corrupt_images,
            "invalid_label_lines": invalid_lines,
            "tiny_boxes": tiny_boxes,
            "boxes_per_class": {names.get(k, str(k)): v for k, v in sorted(class_counts.items())},
        }

    intra_duplicates: Dict[str, int] = Counter()
    cross_split_leaks: List[dict] = []
    for dhash, locs in hash_locations.items():
        if len(locs) <= 1:
            continue
        splits_present = {sp for sp, _ in locs}
        if len(splits_present) > 1:
            cross_split_leaks.append({
                "dhash": hex(dhash),
                "occurrences": [{"split": sp, "file": fn} for sp, fn in locs],
            })
        else:
            only_split = next(iter(splits_present))
            intra_duplicates[only_split] += len(locs) - 1

    if preview_path is not None and preview_candidates:
        _render_audit_preview(preview_candidates, names, preview_path)

    return {
        "data_dir": str(data_dir),
        "nc": nc,
        "splits": split_stats,
        "intra_split_duplicates": dict(intra_duplicates),
        "cross_split_leakage_count": len(cross_split_leaks),
        "cross_split_leakages": cross_split_leaks[:25],
    }


def _collect_source_samples(spec: SourceSpec) -> List[SampleRecord]:
    yaml_path = spec.path / "data.yaml"
    if not yaml_path.is_file():
        raise FileNotFoundError(f"Source missing data.yaml: {spec.path}")

    cfg = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
    meta_path = spec.path / "ingest_meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.is_file() else {}
    src_type = spec.source_type or str(meta.get("source_type", "public"))

    records: List[SampleRecord] = []
    for split in ("train", "val", "test"):
        split_val = cfg.get(split)
        if not split_val:
            continue
        img_dir, lbl_dir = parse_yolo_split_dirs(spec.path, str(split_val))
        if not img_dir.is_dir():
            continue
        for img_path in sorted(img_dir.rglob("*")):
            if img_path.suffix.lower() not in IMAGE_EXTENSIONS:
                continue
            lbl_path = lbl_dir / f"{img_path.stem}.txt"
            if not lbl_path.is_file():
                continue
            classes: Set[int] = set()
            for ln in lbl_path.read_text(encoding="utf-8").splitlines():
                parts = ln.strip().split()
                if parts:
                    classes.add(int(parts[0]))
            default_sess = f"{spec.path.name}_{split}"
            sess_id = extract_session_id(img_path.stem, default_sess)
            records.append(
                SampleRecord(
                    image_path=img_path,
                    label_path=lbl_path,
                    split_origin=split,
                    session_id=f"{spec.path.name}:{sess_id}",
                    source_type=src_type,
                    classes=classes,
                )
            )
    return records


def _apply_source_cap(records: List[SampleRecord], max_per_class: Optional[int]) -> List[SampleRecord]:
    if max_per_class is None or max_per_class <= 0:
        return records
    counts: Counter = Counter()
    kept: List[SampleRecord] = []
    for rec in records:
        if not rec.classes:
            kept.append(rec)
            continue
        if all(counts[c] >= max_per_class for c in rec.classes):
            continue
        kept.append(rec)
        for c in rec.classes:
            counts[c] += 1
    return kept


def _assign_sessions_to_splits(
    sessions: List[str],
    session_sizes: Dict[str, int],
    val_ratio: float,
    test_ratio: float,
    rng: random.Random,
) -> Dict[str, str]:
    """Assign entire capture sessions to train/val/test without splitting any session."""
    if len(sessions) == 1:
        return {sessions[0]: "train"}

    shuffled = list(sessions)
    rng.shuffle(shuffled)
    total = sum(session_sizes[s] for s in shuffled)
    target_test = total * test_ratio
    target_val = total * val_ratio

    assignment: Dict[str, str] = {}
    acc_test = 0
    acc_val = 0
    remaining = len(shuffled)
    for sess in shuffled:
        remaining -= 1
        # Keep at least one session for train.
        if remaining == 0 and "train" not in assignment.values():
            assignment[sess] = "train"
            break
        if test_ratio > 0 and acc_test < target_test and remaining >= 1:
            assignment[sess] = "test"
            acc_test += session_sizes[sess]
        elif val_ratio > 0 and acc_val < target_val and remaining >= 1:
            assignment[sess] = "val"
            acc_val += session_sizes[sess]
        else:
            assignment[sess] = "train"
    return assignment


def build_dataset(
    sources: Sequence[SourceSpec],
    out_dir: Path,
    schema: dict,
    val_ratio: float = 0.15,
    test_ratio: float = 0.10,
    seed: int = 42,
    link_mode: str = "copy",
    preserve_public_splits: bool = True,
    sync_yaml: Optional[Path] = None,
) -> dict:
    """Assemble a session-safe, balanced hybrid dataset ready for YOLO training."""
    if val_ratio + test_ratio >= 0.8:
        raise ValueError("val_ratio + test_ratio must leave room for training data")

    rng = random.Random(seed)
    ensure_yolo_dirs(out_dir, splits=("train", "val", "test"))

    assigned: Dict[str, List[Tuple[SampleRecord, int]]] = {"train": [], "val": [], "test": []}

    for spec in sources:
        records = _apply_source_cap(_collect_source_samples(spec), spec.max_per_class)
        if not records:
            continue

        has_public_splits = (
            preserve_public_splits
            and records[0].source_type == "public"
            and any(r.split_origin in ("val", "test") for r in records)
        )
        if has_public_splits:
            for rec in records:
                target_split = rec.split_origin if rec.split_origin in assigned else "train"
                reps = spec.repeat if target_split == "train" else 1
                assigned[target_split].append((rec, reps))
            continue

        # Session-level split to prevent consecutive frames leaking across train/val/test.
        by_session: Dict[str, List[SampleRecord]] = defaultdict(list)
        for rec in records:
            by_session[rec.session_id].append(rec)
        sess_sizes = {s: len(recs) for s, recs in by_session.items()}
        sess_map = _assign_sessions_to_splits(
            sorted(by_session.keys()), sess_sizes, val_ratio, test_ratio, rng
        )
        for sess_id, recs in by_session.items():
            target_split = sess_map[sess_id]
            reps = spec.repeat if target_split == "train" else 1
            for rec in recs:
                assigned[target_split].append((rec, reps))

    seen_hashes: Dict[int, str] = {}
    counts_by_split: Dict[str, int] = {}
    class_counts_by_split: Dict[str, Counter] = {sp: Counter() for sp in assigned}
    sessions_by_split: Dict[str, Set[str]] = {sp: set() for sp in assigned}
    skipped_cross_leak = 0

    # Write val and test first so cross-source duplicates never sneak into train and val simultaneously.
    for split in ("val", "test", "train"):
        written = 0
        for rec, reps in assigned[split]:
            dhash = compute_dhash(rec.image_path)
            if dhash is not None:
                prev_split = seen_hashes.get(dhash)
                if prev_split is not None and prev_split != split:
                    skipped_cross_leak += 1
                    continue
                seen_hashes.setdefault(dhash, split)

            sessions_by_split[split].add(rec.session_id)
            lbl_lines = [
                ln.strip() for ln in rec.label_path.read_text(encoding="utf-8").splitlines() if ln.strip()
            ]
            for rep_idx in range(reps):
                suffix_rep = "" if rep_idx == 0 else f"_r{rep_idx}"
                safe_name = f"{rec.image_path.stem}{suffix_rep}"
                dst_img = out_dir / "images" / split / f"{safe_name}{rec.image_path.suffix.lower()}"
                dst_lbl = out_dir / "labels" / split / f"{safe_name}.txt"
                transfer_file(rec.image_path, dst_img, mode=link_mode)
                transfer_file(rec.label_path, dst_lbl, mode="copy")
                written += 1
                for ln in lbl_lines:
                    cls_id = int(ln.split()[0])
                    class_counts_by_split[split][cls_id] += 1
        counts_by_split[split] = written

    has_test = counts_by_split.get("test", 0) > 0
    data_yaml = write_data_yaml(out_dir, schema["names"], has_test=has_test)

    if sync_yaml is not None:
        sync_yaml.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "path": str(out_dir.resolve()),
            "train": "images/train",
            "val": "images/val",
        }
        if has_test:
            payload["test"] = "images/test"
        payload["nc"] = len(schema["names"])
        payload["names"] = {int(k): schema["names"][k] for k in sorted(schema["names"].keys())}
        sync_yaml.write_text(
            yaml.safe_dump(payload, default_flow_style=False, sort_keys=False, allow_unicode=True),
            encoding="utf-8",
        )

    manifest = {
        "data_yaml": str(data_yaml),
        "images_per_split": counts_by_split,
        "skipped_cross_split_duplicates": skipped_cross_leak,
        "sessions_per_split": {sp: sorted(s) for sp, s in sessions_by_split.items()},
        "boxes_per_class": {
            sp: {schema["names"][k]: v for k, v in sorted(cnt.items())}
            for sp, cnt in class_counts_by_split.items()
        },
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Audit and assemble hybrid YOLO datasets")
    sub = parser.add_subparsers(dest="command", required=True)

    p_audit = sub.add_parser("audit", help="Inspect dataset integrity, balance, and split leakage")
    p_audit.add_argument("--data-dir", type=Path, required=True)
    p_audit.add_argument("--preview", type=Path, default=None, help="Output path for visual bounding box grid")
    p_audit.add_argument("--preview-count", type=int, default=16)
    p_audit.add_argument("--report-json", type=Path, default=None)

    p_build = sub.add_parser("build", help="Merge curated sources with session-safe splits and balancing")
    p_build.add_argument("--source", action="append", required=True,
                         help="Source spec '<dir>[:repeat[:max_per_class]]' (repeatable)")
    p_build.add_argument("--output", type=Path, required=True)
    p_build.add_argument("--val-ratio", type=float, default=0.15)
    p_build.add_argument("--test-ratio", type=float, default=0.10)
    p_build.add_argument("--seed", type=int, default=42)
    p_build.add_argument("--link-mode", choices=["copy", "hardlink"], default="copy")
    p_build.add_argument("--no-preserve-public-splits", action="store_true")
    p_build.add_argument("--sync-yaml", type=Path, default=None,
                         help="Optional path (e.g. ./dataset_indoor/data.yaml) to point to built dataset")
    p_build.add_argument("--schema", type=Path, default=None)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.command == "audit":
        report = audit_dataset(args.data_dir, preview_path=args.preview, preview_count=args.preview_count)
        if args.report_json:
            args.report_json.parent.mkdir(parents=True, exist_ok=True)
            args.report_json.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        schema = load_class_schema(args.schema)
        specs = [parse_source_spec(s) for s in args.source]
        manifest = build_dataset(
            specs,
            args.output,
            schema,
            val_ratio=args.val_ratio,
            test_ratio=args.test_ratio,
            seed=args.seed,
            link_mode=args.link_mode,
            preserve_public_splits=not args.no_preserve_public_splits,
            sync_yaml=args.sync_yaml,
        )
        print(json.dumps(manifest, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
