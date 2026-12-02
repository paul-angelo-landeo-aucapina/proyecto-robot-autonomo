#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
=========================================================================================
MODULO 2: SCRIPT DE ENTRENAMIENTO Y OPTIMIZACION DE YOLO (LINUX / WINDOWS / GPU / CPU)
Proyecto: Robot Movil Autonomo - Deteccion Optimizada de Personas y Obstaculos
=========================================================================================
Objetivo de Ingenieria:
  - Realizar Transfer Learning acelerado sobre YOLOv11n / YOLOv8n para adaptar el modelo
    a la vista de piso del robot carrito (10 a 25 cm de altura sobre el suelo).
  - Maximizar la tasa de cuadros por segundo y minimizar la latencia de inferencia
    para control reactivo en tiempo real con ESP32 / Raspberry Pi Zero 2 W.
  - Sintonizar hiperparametros de aumento de datos (Data Augmentation) robustos contra
    cambios de iluminacion en interiores, inclinacion por rampas y oclusiones parciales.
=========================================================================================
"""

import sys
import argparse
from pathlib import Path
from ultralytics import YOLO
import torch


def parse_args():
    parser = argparse.ArgumentParser(description="Entrenador YOLO (Personas + Obstaculos) para Robot Movil")
    parser.add_argument("--data", type=str, default="./dataset_personas/data.yaml", help="Ruta al archivo data.yaml")
    parser.add_argument("--model", type=str, default="yolo11n.pt", help="Modelo base preentrenado (yolo11n.pt o yolov8n.pt)")
    parser.add_argument("--epochs", type=int, default=40, help="Numero de epocas de entrenamiento")
    parser.add_argument("--batch", type=int, default=16, help="Tamano de lote (batch size)")
    parser.add_argument("--imgsz", type=int, default=320, help="Resolucion optimizada (256 para RPi Zero 2 W, 320/416 para PC)")
    parser.add_argument("--device", type=str, default="", help="Dispositivo ('0' para GPU NVIDIA, 'cpu' para CPU)")
    parser.add_argument("--project", type=str, default="./entrenamiento_yolo_robot", help="Directorio de salida")
    parser.add_argument("--name", type=str, default="detector_personas_robot", help="Nombre del experimento")
    parser.add_argument("--freeze", type=int, default=10, help="Numero de capas backbone a congelar")
    parser.add_argument("--classes", type=int, nargs="*", default=None, help="Lista opcional de IDs de clase a entrenar")
    parser.add_argument("--export-ncnn", action="store_true", default=False, help="Exportar best.pt a NCNN al finalizar")
    return parser.parse_args()


def check_environment():
    print("\n" + "=" * 70)
    print(" VERIFICACION DE ENTORNO COMPUTACIONAL PYTORCH")
    print("=" * 70)
    print(f"  Version de PyTorch: {torch.__version__}")
    cuda_avail = torch.cuda.is_available()
    print(f"  Aceleracion CUDA GPU: {'DISPONIBLE' if cuda_avail else 'NO DISPONIBLE (Usando CPU)'}")
    if cuda_avail:
        print(f"  Dispositivo GPU: {torch.cuda.get_device_name(0)}")
        print(f"  Memoria VRAM Total: {torch.cuda.get_device_properties(0).total_memory / (1024**2):.1f} MB")
    print("=" * 70 + "\n")
    return "0" if cuda_avail else "cpu"


def main():
    args = parse_args()
    device = args.device if args.device else check_environment()

    data_path = Path(args.data)
    if not data_path.exists():
        print(f"[ERROR] No se encontro el archivo de configuracion de datos: {data_path}")
        print("  Si no tienes dataset propio aun, ejecuta primero:")
        print("    python3 01_dataset_collector.py")
        print("  O usa el modelo preentrenado directamente con 04_yolo_camera_robot_tracker.py")
        sys.exit(1)

    print(f"[ENTRENAMIENTO] Cargando pesos base: {args.model}")
    model = YOLO(args.model)

    print("[ENTRENAMIENTO] Iniciando Transfer Learning especializado...")
    print(f"  Epocas: {args.epochs} | Batch: {args.batch} | Resolucion: {args.imgsz}x{args.imgsz}")
    print(f"  Capas congeladas: {args.freeze} | Dispositivo: {device}")

    train_kwargs = dict(
        data=str(data_path.resolve()),
        epochs=args.epochs,
        batch=args.batch,
        imgsz=args.imgsz,
        device=device,
        project=args.project,
        name=args.name,
        freeze=args.freeze,
        optimizer='AdamW',
        lr0=0.001,
        lrf=0.01,
        warmup_epochs=2.0,
        patience=10,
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
        verbose=True,
    )
    if args.classes is not None:
        train_kwargs["classes"] = args.classes

    model.train(**train_kwargs)

    print("\n" + "=" * 70)
    print(" ENTRENAMIENTO FINALIZADO EXITOSAMENTE")
    print("=" * 70)
    best_weights = Path(args.project) / args.name / "weights" / "best.pt"
    print(f"  Pesos optimos guardados en: {best_weights.resolve()}")
    print(f"  Curvas y metricas en: {Path(args.project) / args.name}")

    if args.export_ncnn and best_weights.exists():
        exported = YOLO(str(best_weights)).export(format="ncnn", imgsz=args.imgsz, half=False)
        print(f"  Modelo NCNN exportado en: {exported}")

    print("\nSiguiente paso:")
    print(f"  python3 03_optimize_export.py --weights {best_weights} --format ncnn --imgsz {args.imgsz}")
    print(f"  python3 04_yolo_camera_robot_tracker.py --weights {best_weights}")
    print("=" * 70 + "\n")


if __name__ == "__main__":
    main()
