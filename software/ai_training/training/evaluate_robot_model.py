#!/usr/bin/env python3
"""Evaluate a trained detector per class and save a readable report."""

from __future__ import annotations

import argparse
import json
import os
import tempfile
from pathlib import Path

import yaml
from ultralytics import YOLO

ROOT = Path(__file__).resolve().parents[3]


def materialize_data(data_file: Path) -> Path:
    """Copy the portable YAML with an absolute path so Ultralytics finds it."""
    data_file = data_file.expanduser().resolve()
    config = yaml.safe_load(data_file.read_text(encoding="utf-8"))
    root = Path(config.get("path", "."))
    if not root.is_absolute():
        root = data_file.parent / root
    config["path"] = str(root.resolve())
    fd, name = tempfile.mkstemp(prefix=".runtime_", suffix=".yaml", dir=data_file.parent)
    os.close(fd)
    runtime = Path(name)
    runtime.write_text(yaml.safe_dump(config, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return runtime


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, default=ROOT / "software/ai_training/models/robot_vision_best.pt")
    parser.add_argument("--data", type=Path, default=ROOT / "dataset_robot/data.yaml")
    parser.add_argument("--imgsz", type=int, default=512)
    parser.add_argument("--batch", type=int, default=16)
    parser.add_argument("--conf", type=float, default=0.001)
    parser.add_argument("--iou", type=float, default=0.6)
    parser.add_argument("--project", type=Path, default=ROOT / "software/ai_training/runs/val")
    parser.add_argument("--name", default="robot_vision_eval")
    args = parser.parse_args()

    runtime = materialize_data(args.data)
    try:
        model = YOLO(str(args.model))
        metrics = model.val(
            data=str(runtime),
            imgsz=args.imgsz,
            batch=args.batch,
            conf=args.conf,
            iou=args.iou,
            device="cpu",
            workers=0,
            plots=True,
            project=str(args.project),
            name=args.name,
            exist_ok=True,
        )
    finally:
        runtime.unlink(missing_ok=True)

    names = model.names
    rows = []
    for index, name in names.items():
        rows.append({
            "class_id": int(index),
            "name": str(name),
            "precision": round(float(metrics.box.p[index]), 4) if index < len(metrics.box.p) else None,
            "recall": round(float(metrics.box.r[index]), 4) if index < len(metrics.box.r) else None,
            "mAP50": round(float(metrics.box.ap50[index]), 4) if index < len(metrics.box.ap50) else None,
            "mAP50-95": round(float(metrics.box.ap[index]), 4) if index < len(metrics.box.ap) else None,
        })
    summary = {
        "model": str(args.model),
        "data": str(args.data),
        "imgsz": args.imgsz,
        "overall": {
            "precision": round(float(metrics.box.mp), 4),
            "recall": round(float(metrics.box.mr), 4),
            "mAP50": round(float(metrics.box.map50), 4),
            "mAP50-95": round(float(metrics.box.map), 4),
        },
        "per_class": rows,
    }
    out_dir = args.project / args.name
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "per_class_metrics.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    lines = [
        "# Métricas por clase",
        "",
        f"Modelo: `{args.model}`",
        f"Datos: `{args.data}`",
        f"imgsz: {args.imgsz}",
        "",
        "| Clase | Precisión | Recall | mAP50 | mAP50-95 |",
        "| :--- | ---: | ---: | ---: | ---: |",
    ]
    for row in rows:
        lines.append(f"| {row['name']} | {row['precision']:.3f} | {row['recall']:.3f} | "
                     f"{row['mAP50']:.3f} | {row['mAP50-95']:.3f} |")
    lines += ["", f"**Global:** P={summary['overall']['precision']:.3f}, R={summary['overall']['recall']:.3f}, "
                  f"mAP50={summary['overall']['mAP50']:.3f}, mAP50-95={summary['overall']['mAP50-95']:.3f}", ""]
    (out_dir / "per_class_metrics.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    print(f"Reporte: {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
