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
import shutil
import argparse
from pathlib import Path
from ultralytics import YOLO

def parse_args():
    parser = argparse.ArgumentParser(description="Exportador y Optimizador YOLO para Raspberry Pi Zero 2 W / Linux")
    parser.add_argument("--weights", type=str, default="./yolo11n.pt", help="Ruta al modelo entrenado (.pt)")
    parser.add_argument("--imgsz", type=int, default=256, help="Resolucion de entrada (256 recomendado para Pi Zero 2 W, 320 para mayor alcance)")
    parser.add_argument("--format", type=str, default="ncnn", choices=["ncnn", "onnx", "openvino", "engine"],
                        help="Formato de exportacion optimizado (ncnn recomendado para ARM Cortex-A53)")
    parser.add_argument("--output-dir", type=str, default=None, help="Directorio destino opcional para copiar el modelo exportado (ej. ../../core_control/models/yolo11n_ncnn_model)")
    parser.add_argument("--half", action="store_true", default=False, help="Cuantizacion FP16 (usar en GPU/OpenVINO, mantener desactivado en NCNN CPU)")
    parser.add_argument("--int8", action="store_true", default=False, help="Cuantizacion INT8 (opcional si se provee dataset de calibracion)")
    parser.add_argument("--data", type=str, default=None, help="Ruta a data.yaml para calibracion INT8")
    return parser.parse_args()

def main():
    args = parse_args()
    weights_path = Path(args.weights)

    if not weights_path.exists():
        print(f"[WARN] No se encontro {weights_path}. Se descargara y optimizara yolo11n.pt por defecto.")
        weights_path = "yolo11n.pt"

    use_half = args.half and args.format != "ncnn"

    print("\n" + "="*70)
    print(" INICIANDO OPTIMIZACION DE INFERENCIA PARA RASPBERRY PI ZERO 2 W")
    print(f"  Modelo origen: {weights_path}")
    print(f"  Formato destino: {args.format.upper()}")
    print(f"  Resolucion: {args.imgsz}x{args.imgsz}")
    print(f"  Cuantizacion FP16: {use_half} | INT8: {args.int8}")
    print("="*70 + "\n")

    model = YOLO(str(weights_path))

    export_kwargs = dict(
        format=args.format,
        imgsz=args.imgsz,
        half=use_half,
    )
    if args.format == "onnx":
        export_kwargs["simplify"] = True
        export_kwargs["opset"] = 12
    if args.int8:
        export_kwargs["int8"] = True
        if args.data:
            export_kwargs["data"] = args.data

    export_output = model.export(**export_kwargs)

    print("\n" + "="*70)
    print(" MODELO EXPORTADO Y OPTIMIZADO")
    print(f"  Archivo/Directorio generado: {export_output}")
    if args.format == "ncnn":
        out_dir = Path(str(export_output))
        if args.output_dir:
            dest_dir = Path(args.output_dir)
            if dest_dir.exists():
                shutil.rmtree(dest_dir)
            shutil.copytree(out_dir, dest_dir)
            out_dir = dest_dir
        param_ok = (out_dir / "model.ncnn.param").exists()
        bin_ok = (out_dir / "model.ncnn.bin").exists()
        print(f"  Verificacion NCNN -> param: {param_ok}, bin: {bin_ok}")
        print("  Uso en RPi Zero 2 W:")
        print(f"    python3 software/core_control/robot_runtime.py --map software/core_control/maps/salon_4x4.json --model {out_dir} --imgsz {args.imgsz}")
    print("="*70 + "\n")

if __name__ == "__main__":
    main()
