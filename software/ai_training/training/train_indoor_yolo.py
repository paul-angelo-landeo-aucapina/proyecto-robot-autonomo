#!/usr/bin/env python3
"""Validate and train the indoor YOLO detector from any working directory."""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=ROOT / "dataset_indoor" / "data.yaml")
    parser.add_argument("--model", type=Path, default=ROOT / "yolo11n.pt")
    parser.add_argument("--epochs", type=int, default=30)
    parser.add_argument("--imgsz", type=int, default=416)
    parser.add_argument("--batch", type=int, default=8)
    parser.add_argument("--device", default="auto", help="auto, cpu, or CUDA device index (e.g. 0)")
    parser.add_argument("--workers", type=int, default=0 if sys.platform == "win32" else 4)
    parser.add_argument("--project", type=Path, default=ROOT / "software" / "ai_training" / "runs" / "detect")
    parser.add_argument("--name", default="robot_indoor")
    parser.add_argument("--patience", type=int, default=8)
    parser.add_argument("--lr0", type=float, default=0.001)
    parser.add_argument("--freeze", type=int, default=10, help="Number of backbone layers to freeze (0 = fine-tune all)")
    parser.add_argument("--cls-pw", type=float, default=0.0, help="Class-imbalance weighting power [0..1]")
    parser.add_argument("--cache", default="", help="Ultralytics cache mode, e.g. ram or disk")
    parser.add_argument("--validate-only", action="store_true", help="Validate dataset and environment without training")
    return parser.parse_args()


def resolve_data_path(data_file: Path, config: dict, split: str) -> Path:
    root = Path(config.get("path", "."))
    if not root.is_absolute():
        root = data_file.parent / root
    value = Path(config[split])
    if value.is_absolute():
        return value
    return root / value


def validate_dataset(data_file: Path) -> tuple[dict, dict[str, list[Path]]]:
    if not data_file.is_file():
        raise ValueError(f"No existe el YAML del dataset: {data_file}")
    config = yaml.safe_load(data_file.read_text(encoding="utf-8"))
    if not isinstance(config, dict) or "train" not in config or "val" not in config:
        raise ValueError("El YAML debe declarar las rutas train y val.")
    names = config.get("names")
    nc = config.get("nc")
    if not isinstance(names, (dict, list)) or not names or int(nc or 0) != len(names):
        raise ValueError("Las clases del YAML no son consistentes: nc debe coincidir con names.")

    splits: dict[str, list[Path]] = {}
    for split in ("train", "val"):
        directory = resolve_data_path(data_file, config, split)
        if not directory.is_dir():
            raise ValueError(f"No existe el directorio {split}: {directory}")
        images = sorted(p for p in directory.rglob("*") if p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES)
        if not images:
            raise ValueError(f"No hay imágenes en {split}: {directory}")
        splits[split] = images

    malformed: list[str] = []
    labeled_images = 0
    for split, images in splits.items():
        directory = resolve_data_path(data_file, config, split)
        labels_dir = directory.parent.parent / "labels" / directory.name
        for image in images:
            label = labels_dir / f"{image.stem}.txt"
            if not label.is_file():
                continue  # YOLO permits images with no objects.
            rows = [line.split() for line in label.read_text(encoding="utf-8").splitlines() if line.strip()]
            if rows:
                labeled_images += 1
            for line_no, row in enumerate(rows, 1):
                try:
                    if len(row) != 5:
                        raise ValueError("se esperan 5 columnas")
                    cls, *xywh = map(float, row)
                    if cls != int(cls) or not 0 <= int(cls) < int(nc):
                        raise ValueError(f"clase {cls} fuera de [0, {int(nc) - 1}]")
                    if any(not 0.0 <= v <= 1.0 for v in xywh) or xywh[2] <= 0 or xywh[3] <= 0:
                        raise ValueError("coordenadas YOLO deben estar normalizadas y con ancho/alto > 0")
                except ValueError as exc:
                    malformed.append(f"{label}:{line_no}: {exc}")
    if malformed:
        raise ValueError("Etiquetas inválidas:\n" + "\n".join(malformed[:20]))
    if not labeled_images:
        raise ValueError("No se encontró ninguna etiqueta YOLO con objetos; no es posible entrenar.")
    return config, splits


def main() -> int:
    args = parse_args()
    try:
        config, splits = validate_dataset(args.data.resolve())
    except (OSError, ValueError, yaml.YAMLError) as exc:
        print(f"[DATASET INVÁLIDO] {exc}", file=sys.stderr)
        return 2

    print(f"Dataset: {args.data.resolve()}")
    print(f"Clases: {config['nc']} | train: {len(splits['train'])} imágenes | val: {len(splits['val'])} imágenes")
    if args.validate_only:
        print("Validación correcta. No se inició entrenamiento.")
        return 0
    if not args.model.is_file():
        print(f"[ERROR] No existe el modelo inicial: {args.model}", file=sys.stderr)
        return 2
    if args.epochs < 1 or args.imgsz < 32 or args.batch == 0:
        print("[ERROR] epochs, imgsz y batch deben ser válidos (batch=-1 permite auto).", file=sys.stderr)
        return 2

    import torch
    from ultralytics import YOLO

    # Ultralytics resolves a relative `path:` against the process working
    # directory, not against data.yaml. Materialise an absolute-path copy so
    # the portable YAML works from any directory.
    runtime_config = dict(config)
    root = Path(config.get("path", "."))
    runtime_config["path"] = str((args.data.resolve().parent / root).resolve() if not root.is_absolute() else root)
    runtime_fd, runtime_name = tempfile.mkstemp(prefix=".runtime_", suffix=".yaml", dir=args.data.resolve().parent)
    os.close(runtime_fd)
    runtime_yaml = Path(runtime_name)
    runtime_yaml.write_text(yaml.safe_dump(runtime_config, sort_keys=False, allow_unicode=True), encoding="utf-8")

    device = args.device
    if device == "auto":
        device = "0" if torch.cuda.is_available() else "cpu"
    print(f"PyTorch {torch.__version__} | CUDA: {torch.cuda.is_available()} | dispositivo: {device}")
    model = YOLO(str(args.model.resolve()))
    try:
        model.train(
            data=str(runtime_yaml),
            epochs=args.epochs,
            imgsz=args.imgsz,
            batch=args.batch,
            device=device,
            workers=args.workers,
            project=str(args.project.resolve()),
            name=args.name,
            exist_ok=False,
            optimizer="AdamW",
            lr0=args.lr0,
            patience=args.patience,
            freeze=args.freeze,
            cls_pw=args.cls_pw,
            cache=args.cache or False,
            hsv_h=0.015,
            hsv_s=0.4,
            hsv_v=0.4,
            degrees=8.0,
            translate=0.1,
            scale=0.3,
            fliplr=0.5,
            mosaic=1.0,
            plots=True,
            save=True,
            seed=42,
            deterministic=True,
        )
    finally:
        runtime_yaml.unlink(missing_ok=True)
    best = args.project.resolve() / args.name / "weights" / "best.pt"
    if not best.is_file():
        print("[ERROR] Ultralytics terminó sin generar best.pt.", file=sys.stderr)
        return 1
    print(f"MEJOR_MODELO={best}")
    print(f"RESULTADOS={best.parent.parent}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
