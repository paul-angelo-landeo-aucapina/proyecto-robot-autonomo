#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
=========================================================================================
MODULO 3: EXPORTACION Y OPTIMIZACION DE MODELO YOLO PARA EMBEBIDOS LINUX (SBC / PC)
Proyecto: Robot Movil Autonomo - Deteccion de Personas en Tiempo Real
=========================================================================================
Objetivo:
  - Convertir el modelo entrenado PyTorch (.pt) a formatos de inferencia de alto rendimiento:
      1. ONNX (Open Neural Network Exchange): Compatible universalmente en Linux CPU/GPU.
      2. OpenVINO / NCNN / TensorRT: Para maxima aceleracion en placas SBC (Raspberry Pi 4/5,
         NVIDIA Jetson, Intel NUC).
  - Aplicar cuantizacion a media precision (FP16) para duplicar la tasa de FPS y reducir
    el consumo termico y de bateria en la plataforma robotica.
=========================================================================================
"""

import sys
import argparse
from pathlib import Path
from ultralytics import YOLO

def parse_args():
    parser = argparse.ArgumentParser(description="Exportador y Optimizador YOLO para Linux")
    parser.add_argument("--weights", type=str, default="./yolov8n.pt", help="Ruta al modelo entrenado (.pt)")
    parser.add_argument("--imgsz", type=int, default=416, help="Resolucion de entrada (416 o 320)")
    parser.add_argument("--format", type=str, default="onnx", choices=["onnx", "openvino", "engine", "ncnn"],
                        help="Formato de exportacion optimizado")
    parser.add_argument("--half", action="store_true", default=True, help="Cuantizacion FP16 (media precision)")
    return parser.parse_args()

def main():
    args = parse_args()
    weights_path = Path(args.weights)

    if not weights_path.exists():
        print(f"[WARN] No se encontro {weights_path}. Se descargara y optimizara yolov8n.pt por defecto.")
        weights_path = "yolov8n.pt"

    print("\n" + "="*70)
    print(" INICIANDO OPTIMIZACION DE INFERENCIA PARA LINUX EMBEBIDO")
    print(f"  Modelo origen: {weights_path}")
    print(f"  Formato destino: {args.format.upper()}")
    print(f"  Resolucion: {args.imgsz}x{args.imgsz}")
    print(f"  Cuantizacion FP16: {args.half}")
    print("="*70 + "\n")

    model = YOLO(str(weights_path))

    # Exportar con parametros optimizados para Linux
    export_output = model.export(
        format=args.format,
        imgsz=args.imgsz,
        half=args.half,
        simplify=True,    # Optimizar grafos ONNX eliminando nodos redundantes
        opset=12
    )

    print("\n" + "="*70)
    print(" MODELO EXPORTADO Y OPTIMIZADO")
    print(f"  Archivo generado: {export_output}")
    print("  Rendimiento esperado: 2x - 4x incremento de FPS frente a PyTorch estandar.")
    print("="*70 + "\n")

if __name__ == "__main__":
    main()
