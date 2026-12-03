#!/usr/bin/env python3
"""Single-entry PC orchestrator to download, curate, audit, build, train, and export for RPi Zero 2 W."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional

import yaml

from dataset_download import (
    download_coco_selective,
    download_openimages_class,
    download_yolo_zip,
)
from dataset_ingest import autolabel_session, ingest_yolo
from dataset_manager import SourceSpec, audit_dataset, build_dataset
from dataset_schema import IMAGE_EXTENSIONS, load_class_schema

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent / "pipeline_config.yaml"
REPO_ROOT = Path(__file__).resolve().parents[3]


def load_pipeline_config(config_path: Optional[Path] = None) -> dict:
    path = Path(config_path) if config_path else DEFAULT_CONFIG_PATH
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def _resolve_repo_path(repo_root: Path, rel_or_abs: str | Path) -> Path:
    p = Path(rel_or_abs)
    return p if p.is_absolute() else (repo_root / p)


def ensure_datasets_tree(cfg: dict, repo_root: Path = REPO_ROOT) -> Dict[str, Path]:
    """Create standard raw/curated/ready directory hierarchy."""
    ds_root = _resolve_repo_path(repo_root, cfg.get("datasets_root", "datasets"))
    paths = {
        "root": ds_root,
        "raw_public": ds_root / "raw" / "public",
        "raw_robot": _resolve_repo_path(repo_root, cfg["robot_captures"]["raw_dir"]),
        "curated": ds_root / "curated",
        "ready": ds_root / "ready",
    }
    for p in paths.values():
        p.mkdir(parents=True, exist_ok=True)
    return paths


def _count_images_in(directory: Path) -> int:
    if not directory.is_dir():
        return 0
    return sum(1 for p in directory.rglob("*") if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS)


def _count_nonempty_labels(directory: Path) -> int:
    if not directory.is_dir():
        return 0
    return sum(1 for p in directory.rglob("*.txt") if p.is_file() and p.read_text(encoding="utf-8").strip())


def _read_curated_meta(cur_dir: Path) -> dict:
    meta_path = cur_dir / "ingest_meta.json"
    if meta_path.is_file():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if not meta.get("boxes_per_class") and meta.get("boxes_shoe") is not None:
            meta["boxes_per_class"] = {"shoe": int(meta["boxes_shoe"])}
        return meta
    split_metas = sorted(cur_dir.glob("ingest_*_meta.json"))
    if not split_metas:
        return {}
    boxes: Dict[str, int] = {}
    source_type = "public"
    for sp_path in split_metas:
        sp_data = json.loads(sp_path.read_text(encoding="utf-8"))
        source_type = sp_data.get("source_type", source_type)
        for cname, cnt in (sp_data.get("boxes_per_class") or {}).items():
            boxes[cname] = boxes.get(cname, 0) + int(cnt)
    return {"source_type": source_type, "boxes_per_class": boxes}


def get_pipeline_status(cfg: dict, schema: dict, repo_root: Path = REPO_ROOT) -> dict:
    """Inspect datasets/ and the exported RPi NCNN model to show readiness."""
    dirs = ensure_datasets_tree(cfg, repo_root)
    robot_sessions = []
    for sess_dir in sorted(dirs["raw_robot"].iterdir()):
        if not sess_dir.is_dir():
            continue
        imgs = _count_images_in(sess_dir)
        nonempty = _count_nonempty_labels(sess_dir)
        robot_sessions.append({
            "session_id": sess_dir.name,
            "images": imgs,
            "labeled_nonempty": nonempty,
        })

    curated_sources = []
    for cur_dir in sorted(dirs["curated"].iterdir()):
        if not cur_dir.is_dir() or not (cur_dir / "data.yaml").is_file():
            continue
        meta = _read_curated_meta(cur_dir)
        curated_sources.append({
            "name": cur_dir.name,
            "source_type": meta.get("source_type", "unknown"),
            "images": _count_images_in(cur_dir / "images"),
            "boxes_per_class": meta.get("boxes_per_class", {}),
        })

    ready_dir = _resolve_repo_path(repo_root, cfg["ready_dir"])
    manifest_path = ready_dir / "manifest.json"
    ready_manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.is_file() else None

    ncnn_dir = _resolve_repo_path(repo_root, cfg["train"]["ncnn_output_dir"])
    ncnn_meta_path = ncnn_dir / "metadata.yaml"
    ncnn_status: dict = {"exists": ncnn_meta_path.is_file(), "is_custom_model": False, "nc": 0}
    if ncnn_meta_path.is_file():
        meta = yaml.safe_load(ncnn_meta_path.read_text(encoding="utf-8"))
        names = meta.get("names", {})
        names_vals = list(names) if isinstance(names, list) else list(names.values())
        required_custom = ("shoe", "leg", "hand")
        ncnn_status = {
            "exists": True,
            "imgsz": meta.get("imgsz"),
            "nc": len(names_vals),
            "has_shoe": "shoe" in names_vals,
            "has_leg": "leg" in names_vals,
            "has_hand": "hand" in names_vals,
            "is_custom_model": len(names_vals) == len(schema["names"]) and all(c in names_vals for c in required_custom),
        }

    return {
        "datasets_root": str(dirs["root"]),
        "robot_sessions": robot_sessions,
        "curated_sources": curated_sources,
        "ready_dataset": {
            "path": str(ready_dir),
            "built": ready_manifest is not None,
            "images_per_split": (ready_manifest or {}).get("images_per_split", {}),
            "boxes_per_class": (ready_manifest or {}).get("boxes_per_class", {}),
        },
        "rpi_ncnn_model": ncnn_status,
    }


def run_prepare(
    cfg: dict,
    schema: dict,
    repo_root: Path = REPO_ROOT,
    extra_zips: Optional[List[str]] = None,
    skip_coco: bool = False,
    skip_openimages: bool = False,
) -> dict:
    """Download and curate enabled public datasets into datasets/curated/."""
    dirs = ensure_datasets_tree(cfg, repo_root)
    reports: dict = {}
    link_mode = cfg.get("build", {}).get("link_mode", "copy")

    coco_cfg = cfg["public_sources"]["coco"]
    if coco_cfg.get("enabled", True) and not skip_coco:
        reports["coco_indoor"] = download_coco_selective(
            raw_dir=dirs["raw_public"] / "coco_2017",
            out_dir=dirs["curated"] / "coco_indoor",
            schema=schema,
            max_per_class=int(coco_cfg.get("max_per_class", 1200)),
            bg_limit=int(coco_cfg.get("bg_limit", 150)),
            workers=int(coco_cfg.get("workers", 8)),
            link_mode=link_mode,
        )

    oi_csv_cache = dirs["raw_public"] / "openimages_shoe"
    for target_cls in ("shoe", "leg", "hand"):
        key = f"openimages_{target_cls}"
        oi_cfg = cfg["public_sources"].get(key, {})
        if oi_cfg.get("enabled", False) and not skip_openimages:
            reports[key] = download_openimages_class(
                target_class=target_cls,
                raw_dir=dirs["raw_public"] / key,
                out_dir=dirs["curated"] / key,
                schema=schema,
                max_images=int(oi_cfg.get("max_images", 1200)),
                workers=int(oi_cfg.get("workers", 8)),
                link_mode=link_mode,
                csv_cache_dir=oi_csv_cache,
            )

    all_zips = list(cfg["public_sources"].get("extra_zips") or [])
    if extra_zips:
        for raw_item in extra_zips:
            if "=" in raw_item:
                tag, src = raw_item.split("=", 1)
            else:
                tag = Path(raw_item).stem
                src = raw_item
            all_zips.append({"tag": tag, "source": src})

    for item in all_zips:
        tag = str(item["tag"])
        reports[tag] = download_yolo_zip(
            zip_source=str(item["source"]),
            raw_dir=dirs["raw_public"],
            out_dir=dirs["curated"] / tag,
            schema=schema,
            tag=tag,
            link_mode=link_mode,
        )
    return reports


def run_autolabel_robot(
    cfg: dict,
    schema: dict,
    repo_root: Path = REPO_ROOT,
    force_autolabel: bool = False,
) -> dict:
    """Curate all captured robot sessions, auto-labeling raw/unlabeled sessions with teacher."""
    dirs = ensure_datasets_tree(cfg, repo_root)
    rc_cfg = cfg["robot_captures"]
    link_mode = cfg.get("build", {}).get("link_mode", "copy")
    results = {}

    for sess_dir in sorted(dirs["raw_robot"].iterdir()):
        if not sess_dir.is_dir():
            continue
        if _count_images_in(sess_dir) == 0:
            continue
        out_dir = dirs["curated"] / f"robot_{sess_dir.name}"
        has_labels = (sess_dir / "data.yaml").is_file() and _count_nonempty_labels(sess_dir) > 0
        if has_labels and not force_autolabel:
            results[sess_dir.name] = ingest_yolo(
                sess_dir / "data.yaml",
                out_dir,
                schema,
                source_tag=sess_dir.name,
                source_type="robot",
                link_mode=link_mode,
            )
        else:
            results[sess_dir.name] = autolabel_session(
                sess_dir,
                out_dir,
                schema,
                weights=str(rc_cfg.get("teacher_weights", "yolov8s-worldv2.pt")),
                conf=float(rc_cfg.get("conf", 0.35)),
                open_vocab=bool(rc_cfg.get("open_vocab", True)),
                link_mode=link_mode,
            )
    return results


def discover_curated_specs(cfg: dict, repo_root: Path = REPO_ROOT) -> List[SourceSpec]:
    """Collect curated datasets and apply source repeat/cap weights from pipeline_config.yaml."""
    dirs = ensure_datasets_tree(cfg, repo_root)
    coco_cfg = cfg["public_sources"]["coco"]
    robot_repeat = int(cfg["robot_captures"].get("repeat", 3))

    specs: List[SourceSpec] = []
    for cur_dir in sorted(dirs["curated"].iterdir()):
        if not cur_dir.is_dir() or not (cur_dir / "data.yaml").is_file():
            continue
        if _count_images_in(cur_dir / "images") == 0:
            continue
        name = cur_dir.name
        if name == "coco_indoor":
            cap = int(coco_cfg.get("cap_in_build", 1200)) or None
            specs.append(SourceSpec(cur_dir, repeat=int(coco_cfg.get("repeat", 1)), max_per_class=cap, source_type="public"))
        elif name in ("openimages_shoe", "openimages_leg", "openimages_hand"):
            oi_cfg = cfg["public_sources"].get(name, {})
            cap = int(oi_cfg.get("cap_in_build", 0)) or None
            specs.append(SourceSpec(cur_dir, repeat=int(oi_cfg.get("repeat", 2)), max_per_class=cap, source_type="public"))
        elif name.startswith("robot_"):
            specs.append(SourceSpec(cur_dir, repeat=robot_repeat, max_per_class=None, source_type="robot"))
        else:
            specs.append(SourceSpec(cur_dir, repeat=1, max_per_class=None))
    return specs


def run_build_and_audit(cfg: dict, schema: dict, repo_root: Path = REPO_ROOT) -> dict:
    """Merge curated sources into ready dataset and run integrity/leakage audit."""
    specs = discover_curated_specs(cfg, repo_root)
    if not specs:
        raise RuntimeError("No curated datasets found in datasets/curated/. Run 'prepare' or 'autolabel-robot' first.")

    ready_dir = _resolve_repo_path(repo_root, cfg["ready_dir"])
    sync_yaml = _resolve_repo_path(repo_root, cfg["sync_data_yaml"]) if cfg.get("sync_data_yaml") else None
    bcfg = cfg.get("build", {})

    manifest = build_dataset(
        specs,
        ready_dir,
        schema,
        val_ratio=float(bcfg.get("val_ratio", 0.15)),
        test_ratio=float(bcfg.get("test_ratio", 0.10)),
        seed=int(bcfg.get("seed", 42)),
        link_mode=str(bcfg.get("link_mode", "hardlink")),
        sync_yaml=sync_yaml,
    )
    audit = audit_dataset(ready_dir, preview_path=ready_dir / "audit_preview.jpg")
    return {"manifest": manifest, "audit": audit}


def run_train_and_export(cfg: dict, repo_root: Path = REPO_ROOT) -> None:
    """Execute 2-stage YOLO training and validated NCNN export for Raspberry Pi Zero 2 W."""
    tcfg = cfg["train"]
    ready_yaml = _resolve_repo_path(repo_root, cfg["ready_dir"]) / "data.yaml"
    if not ready_yaml.is_file():
        raise FileNotFoundError(f"Ready dataset missing: {ready_yaml}. Run 'build' first.")

    train_script = Path(__file__).resolve().parent / "02_train_yolo_person.py"
    export_script = Path(__file__).resolve().parent / "03_optimize_export.py"
    project_dir = _resolve_repo_path(repo_root, tcfg["project"])
    exp_name = str(tcfg["name"])
    ncnn_out = _resolve_repo_path(repo_root, tcfg["ncnn_output_dir"])

    subprocess.run([
        sys.executable, str(train_script),
        "--data", str(ready_yaml),
        "--model", str(tcfg["base_model"]),
        "--imgsz", str(tcfg["imgsz"]),
        "--batch", str(tcfg["batch"]),
        "--epochs", str(tcfg["stage1_epochs"]),
        "--two-stage",
        "--stage2-epochs", str(tcfg["stage2_epochs"]),
        "--project", str(project_dir),
        "--name", exp_name,
    ], check=True)

    best_pt = project_dir / f"{exp_name}_stage2" / "weights" / "best.pt"
    if not best_pt.is_file():
        best_pt = project_dir / exp_name / "weights" / "best.pt"

    subprocess.run([
        sys.executable, str(export_script),
        "--weights", str(best_pt),
        "--format", "ncnn",
        "--imgsz", str(tcfg["imgsz"]),
        "--output-dir", str(ncnn_out),
    ], check=True)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="PC Pipeline Orchestrator for Robot Vision Datasets & Training")
    parser.add_argument("--config", type=Path, default=None, help="Path to pipeline_config.yaml")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("status", help="Inspect datasets/ and RPi NCNN readiness")

    p_prep = sub.add_parser("prepare", help="Download and curate public datasets (COCO + Open Images shoe)")
    p_prep.add_argument("--skip-coco", action="store_true")
    p_prep.add_argument("--skip-openimages", action="store_true")
    p_prep.add_argument("--extra-zip", action="append", default=[], help="Extra YOLO zip as 'tag=path_or_url'")

    p_auto = sub.add_parser("autolabel-robot", help="Curate/auto-label captured sessions in datasets/raw/robot_captures")
    p_auto.add_argument("--force-autolabel", action="store_true", help="Re-label even if session already has labels")

    sub.add_parser("build", help="Merge curated sources into datasets/ready/indoor_v1 and audit")
    sub.add_parser("train-export", help="Train 2-stage YOLO11n and export NCNN 256x256 for RPi")

    p_all = sub.add_parser("all", help="Run prepare -> autolabel-robot -> build (and optionally --train)")
    p_all.add_argument("--skip-coco", action="store_true")
    p_all.add_argument("--skip-openimages", action="store_true")
    p_all.add_argument("--extra-zip", action="append", default=[])
    p_all.add_argument("--train", action="store_true", help="Also launch training + NCNN export after build")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    cfg = load_pipeline_config(args.config)
    schema = load_class_schema()

    if args.command == "status":
        print(json.dumps(get_pipeline_status(cfg, schema), indent=2, ensure_ascii=False))
    elif args.command == "prepare":
        print(json.dumps(
            run_prepare(cfg, schema, extra_zips=args.extra_zip,
                        skip_coco=args.skip_coco, skip_openimages=args.skip_openimages),
            indent=2, ensure_ascii=False,
        ))
    elif args.command == "autolabel-robot":
        print(json.dumps(
            run_autolabel_robot(cfg, schema, force_autolabel=args.force_autolabel),
            indent=2, ensure_ascii=False,
        ))
    elif args.command == "build":
        print(json.dumps(run_build_and_audit(cfg, schema), indent=2, ensure_ascii=False))
    elif args.command == "train-export":
        run_train_and_export(cfg)
    elif args.command == "all":
        prep = run_prepare(cfg, schema, extra_zips=args.extra_zip,
                           skip_coco=args.skip_coco, skip_openimages=args.skip_openimages)
        auto = run_autolabel_robot(cfg, schema)
        built = run_build_and_audit(cfg, schema)
        print(json.dumps({"prepare": prep, "autolabel_robot": auto, "build": built}, indent=2, ensure_ascii=False))
        if args.train:
            run_train_and_export(cfg)


if __name__ == "__main__":
    main()
