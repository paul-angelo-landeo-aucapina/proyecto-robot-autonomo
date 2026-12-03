#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
=========================================================================================
MODULO 3: EXPORTACION Y OPTIMIZACION DE MODELO YOLO PARA EMBEBIDOS LINUX (SBC / PC)
Proyecto: Robot Movil Autonomo - Deteccion de Personas y Obstaculos en Tiempo Real
=========================================================================================
Exporta a NCNN/ONNX/OpenVINO/Engine y verifica el contrato estricto de VisionDetector /
NCNNDetector antes de copiar el modelo hacia software/core_control/models/.
=========================================================================================
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

import numpy as np
from ultralytics import YOLO


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Exportador y Optimizador YOLO para Raspberry Pi Zero 2 W / Linux")
    parser.add_argument("--weights", type=str, default="./yolo11n.pt", help="Ruta al modelo entrenado (.pt)")
    parser.add_argument("--imgsz", type=int, default=256, help="Resolucion de entrada (256 recomendado para Pi Zero 2 W)")
    parser.add_argument("--format", type=str, default="ncnn", choices=["ncnn", "onnx", "openvino", "engine"],
                        help="Formato de exportacion optimizado (ncnn recomendado para ARM Cortex-A53)")
    parser.add_argument("--output-dir", type=str, default=None,
                        help="Directorio destino opcional (ej. software/core_control/models/yolo11n_ncnn_model)")
    parser.add_argument("--half", action="store_true", default=False,
                        help="Cuantizacion FP16 (usar en GPU/OpenVINO, mantener desactivado en NCNN CPU)")
    parser.add_argument("--int8", action="store_true", default=False,
                        help="Cuantizacion INT8 (requiere data.yaml de calibracion)")
    parser.add_argument("--data", type=str, default=None, help="Ruta a data.yaml para calibracion INT8")
    parser.add_argument("--skip-verify", action="store_true", help="Omitir smoke test con VisionDetector")
    return parser.parse_args()


def verify_ncnn_contract(model_dir: Path, imgsz: int) -> dict:
    """Validate metadata.yaml, NCNN weights, and real VisionDetector inference on a dummy frame."""
    core_dir = Path(__file__).resolve().parents[2] / "core_control"
    if str(core_dir) not in sys.path:
        sys.path.insert(0, str(core_dir))
    from vision_detector import VisionDetector

    det = VisionDetector(model_path=str(model_dir), imgsz=imgsz, conf=0.25)
    dummy = np.zeros((240, 320, 3), dtype=np.uint8)
    _ = det.detect(dummy)
    return {
        "verified": True,
        "imgsz": imgsz,
        "active_classes": dict(det._active_class_map),
    }


def main() -> None:
    args = parse_args()
    weights_path = Path(args.weights)

    if not weights_path.exists():
        print(f"[WARN] No se encontro {weights_path}. Se usara yolo11n.pt por defecto.")
        weights_arg = "yolo11n.pt"
    else:
        weights_arg = str(weights_path)

    use_half = args.half and args.format != "ncnn"

    print("\n" + "=" * 70)
    print(" INICIANDO OPTIMIZACION DE INFERENCIA PARA RASPBERRY PI ZERO 2 W")
    print(f"  Modelo origen: {weights_arg}")
    print(f"  Formato destino: {args.format.upper()}")
    print(f"  Resolucion: {args.imgsz}x{args.imgsz}")
    print(f"  Cuantizacion FP16: {use_half} | INT8: {args.int8}")
    print("=" * 70 + "\n")

    model = YOLO(weights_arg)
    export_kwargs = dict(format=args.format, imgsz=args.imgsz, half=use_half)
    if args.format == "onnx":
        export_kwargs["simplify"] = True
        export_kwargs["opset"] = 12
    if args.int8:
        export_kwargs["int8"] = True
        if args.data:
            export_kwargs["data"] = args.data

    export_output = model.export(**export_kwargs)

    print("\n" + "=" * 70)
    print(" MODELO EXPORTADO Y OPTIMIZADO")
    print(f"  Archivo/Directorio generado: {export_output}")
    if args.format == "ncnn":
        out_dir = Path(str(export_output))
        if not args.skip_verify:
            check = verify_ncnn_contract(out_dir, args.imgsz)
            print(f"  Smoke test VisionDetector OK -> clases activas: {check['active_classes']}")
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
    print("=" * 70 + "\n")


if __name__ == "__main__":
    main()
