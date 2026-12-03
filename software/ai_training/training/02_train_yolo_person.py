#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
=========================================================================================
MODULO 2: SCRIPT DE ENTRENAMIENTO Y OPTIMIZACION DE YOLO (LINUX / UBUNTU / GPU / CPU)
Proyecto: Robot Movil Autonomo - Deteccion Optimizada de Personas y Obstaculos Bajos
=========================================================================================
Soporta:
  - Entrenamiento estandar en 1 etapa o Transfer Learning en 2 etapas (--two-stage):
      Etapa 1: dataset mixto (publico + robot) con backbone congelado.
      Etapa 2: fine-tuning de bajo LR con todo el modelo o menor congelamiento para adaptar
               a perspectiva rasante (-10 deg) y objetos del suelo (ej. shoe).
  - Filtro --classes por nombre ('person chair shoe') o IDs validados contra data.yaml.
  - Evaluacion automatica sobre split='test' cuando esta definido en data.yaml.
=========================================================================================
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Dict, List, Optional

import torch
import yaml
from ultralytics import YOLO


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Entrenador YOLO Multi-Clase (Personas + Obstaculos) para RPi Zero 2 W")
    parser.add_argument("--data", type=str, default="./datasets/ready/indoor_v1/data.yaml",
                        help="Ruta al archivo data.yaml (por defecto datasets/ready/indoor_v1/data.yaml)")
    parser.add_argument("--model", type=str, default="yolo11n.pt", help="Modelo base preentrenado (yolo11n.pt o yolov8n.pt)")
    parser.add_argument("--epochs", type=int, default=40, help="Epocas de entrenamiento (Etapa 1 si --two-stage)")
    parser.add_argument("--batch", type=int, default=16, help="Tamano de lote (batch size)")
    parser.add_argument("--imgsz", type=int, default=256, help="Resolucion optimizada para RPi Zero 2 W (256 o 320)")
    parser.add_argument("--device", type=str, default="", help="Dispositivo ('0' para GPU NVIDIA, 'cpu' para CPU Linux)")
    parser.add_argument("--project", type=str, default="./entrenamiento_yolo_robot", help="Directorio de salida")
    parser.add_argument("--name", type=str, default="detector_robot_indoor", help="Nombre del experimento")
    parser.add_argument("--freeze", type=int, default=10, help="Capas backbone a congelar en Etapa 1")
    parser.add_argument("--lr0", type=float, default=0.001, help="Learning rate inicial Etapa 1")
    parser.add_argument("--classes", type=str, nargs="*", default=None,
                        help="Nombres de clase o IDs locales de data.yaml (ej. --classes person chair shoe)")
    parser.add_argument("--two-stage", action="store_true",
                        help="Ejecutar Etapa 2 de fine-tuning con LR bajo despues de Etapa 1")
    parser.add_argument("--stage2-data", type=str, default=None,
                        help="data.yaml opcional para Etapa 2 (por defecto reutiliza --data)")
    parser.add_argument("--stage2-epochs", type=int, default=20, help="Epocas de Etapa 2")
    parser.add_argument("--stage2-lr0", type=float, default=0.0003, help="Learning rate inicial Etapa 2")
    parser.add_argument("--stage2-freeze", type=int, default=0, help="Capas congeladas en Etapa 2")
    parser.add_argument("--export-ncnn", action="store_true", default=False,
                        help="Exportar automaticamente best.pt final a NCNN")
    return parser.parse_args()


def _load_yaml_names(data_yaml_path: Path) -> Dict[int, str]:
    cfg = yaml.safe_load(data_yaml_path.read_text(encoding="utf-8"))
    raw = cfg.get("names", {})
    if isinstance(raw, list):
        return dict(enumerate(str(v) for v in raw))
    return {int(k): str(v) for k, v in raw.items()}


def resolve_class_filter(classes_arg: Optional[List[str]], data_yaml_path: Path) -> Optional[List[int]]:
    """Resolve class names or local IDs against data.yaml, rejecting out-of-range COCO IDs."""
    if not classes_arg:
        return None
    names = _load_yaml_names(data_yaml_path)
    norm_to_id = {v.strip().lower().replace(" ", "_"): k for k, v in names.items()}
    resolved: List[int] = []
    for item in classes_arg:
        token = str(item).strip()
        if token.isdigit():
            cid = int(token)
            if cid not in names:
                raise ValueError(
                    f"Class ID {cid} does not exist in {data_yaml_path.name} (valid IDs: {sorted(names.keys())}). "
                    "Pass class names like --classes person chair shoe."
                )
            resolved.append(cid)
        else:
            norm = token.lower().replace("-", "_").replace(" ", "_")
            if norm not in norm_to_id:
                raise ValueError(
                    f"Unknown class '{token}' in {data_yaml_path.name} (available: {list(names.values())})"
                )
            resolved.append(norm_to_id[norm])
    return sorted(set(resolved))


def check_environment() -> str:
    print("\n" + "=" * 70)
    print(" VERIFICACION DE ENTORNO COMPUTACIONAL LINUX / PYTORCH")
    print("=" * 70)
    print(f"  Version de PyTorch: {torch.__version__}")
    cuda_avail = torch.cuda.is_available()
    print(f"  Aceleracion CUDA GPU: {'DISPONIBLE' if cuda_avail else 'NO DISPONIBLE (Usando CPU)'}")
    if cuda_avail:
        print(f"  Dispositivo GPU: {torch.cuda.get_device_name(0)}")
        print(f"  Memoria VRAM Total: {torch.cuda.get_device_properties(0).total_memory / (1024**2):.1f} MB")
    print("=" * 70 + "\n")
    return "0" if cuda_avail else "cpu"


def _build_train_kwargs(
    data_path: Path,
    epochs: int,
    batch: int,
    imgsz: int,
    device: str,
    project: str,
    name: str,
    freeze: int,
    lr0: float,
    mosaic: float,
    close_mosaic: int,
    class_ids: Optional[List[int]],
) -> dict:
    kwargs = dict(
        data=str(data_path.resolve()),
        epochs=epochs,
        batch=batch,
        imgsz=imgsz,
        device=device,
        project=project,
        name=name,
        freeze=freeze,
        optimizer="AdamW",
        lr0=lr0,
        lrf=0.01,
        warmup_epochs=2.0,
        patience=10,
        # Aumentos adaptados a camara fija a ras de suelo (-10 deg)
        hsv_h=0.015,
        hsv_s=0.4,
        hsv_v=0.4,
        degrees=8.0,
        translate=0.1,
        scale=0.5,
        perspective=0.0005,
        fliplr=0.5,
        flipud=0.0,
        mosaic=mosaic,
        close_mosaic=close_mosaic,
        plots=True,
        save=True,
        verbose=True,
    )
    if class_ids is not None:
        kwargs["classes"] = class_ids
    return kwargs


def main() -> None:
    args = parse_args()
    device = args.device if args.device else check_environment()

    data_path = Path(args.data)
    if not data_path.exists():
        print(f"[ERROR] No se encontro data.yaml: {data_path}")
        print("  Construye primero el dataset hibrido con:")
        print("    python3 software/ai_training/training/dataset_manager.py build ...")
        sys.exit(1)

    class_ids = resolve_class_filter(args.classes, data_path)

    print(f"[ENTRENAMIENTO - ETAPA 1] Pesos base: {args.model} | Clases: {class_ids or 'TODAS'}")
    model = YOLO(args.model)
    stage1_kwargs = _build_train_kwargs(
        data_path=data_path,
        epochs=args.epochs,
        batch=args.batch,
        imgsz=args.imgsz,
        device=device,
        project=args.project,
        name=args.name,
        freeze=args.freeze,
        lr0=args.lr0,
        mosaic=1.0,
        close_mosaic=min(10, max(1, args.epochs // 4)),
        class_ids=class_ids,
    )
    model.train(**stage1_kwargs)
    best_weights = Path(args.project) / args.name / "weights" / "best.pt"

    if args.two_stage and best_weights.exists():
        stage2_data = Path(args.stage2_data) if args.stage2_data else data_path
        stage2_classes = resolve_class_filter(args.classes, stage2_data)
        stage2_name = f"{args.name}_stage2"
        print(f"\n[ENTRENAMIENTO - ETAPA 2] Fine-tuning desde {best_weights} (lr0={args.stage2_lr0})...")
        stage2_model = YOLO(str(best_weights))
        stage2_kwargs = _build_train_kwargs(
            data_path=stage2_data,
            epochs=args.stage2_epochs,
            batch=args.batch,
            imgsz=args.imgsz,
            device=device,
            project=args.project,
            name=stage2_name,
            freeze=args.stage2_freeze,
            lr0=args.stage2_lr0,
            mosaic=0.3,
            close_mosaic=min(5, max(1, args.stage2_epochs // 4)),
            class_ids=stage2_classes,
        )
        stage2_model.train(**stage2_kwargs)
        stage2_best = Path(args.project) / stage2_name / "weights" / "best.pt"
        if stage2_best.exists():
            best_weights = stage2_best

    eval_cfg = yaml.safe_load(data_path.read_text(encoding="utf-8"))
    if eval_cfg.get("test") and best_weights.exists():
        print("\n[EVALUACION] Validando modelo final sobre split='test'...")
        test_metrics = YOLO(str(best_weights)).val(data=str(data_path.resolve()), split="test", imgsz=args.imgsz)
        print(f"  Test mAP50: {test_metrics.box.map50:.4f} | mAP50-95: {test_metrics.box.map:.4f}")

    print("\n" + "=" * 70)
    print(" ENTRENAMIENTO FINALIZADO EXITOSAMENTE")
    print(f"  Pesos optimos: {best_weights.resolve()}")
    if args.export_ncnn and best_weights.exists():
        exported = YOLO(str(best_weights)).export(format="ncnn", imgsz=args.imgsz, half=False)
        print(f"  Modelo NCNN exportado en: {exported}")
    print("\nSiguiente paso para desplegar en Raspberry Pi Zero 2 W:")
    print(f"  python3 software/ai_training/training/03_optimize_export.py --weights {best_weights} --format ncnn --imgsz {args.imgsz} --output-dir software/core_control/models/yolo11n_ncnn_model")
    print("=" * 70 + "\n")


if __name__ == "__main__":
    main()
