#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
=========================================================================================
MODULO 1: RECOLECTOR POR SESION Y AUTO-ETIQUETADOR DE DATASET PARA ROBOT CARRITO (LINUX)
Proyecto: Robot Movil Autonomo con Deteccion de Personas y Objetos Bajos (YOLO + RPi/ESP32)
=========================================================================================
Mejoras clave:
  - Organiza cada grabacion en una sesion aislada (`<output-dir>/<session_id>/`) para
    evitar fuga temporal entre train/val/test (el split se realiza en dataset_manager.py).
  - Permite guardar muestras negativas/fondo (tecla 'b' o --save-empty-every) y frames
    sin detecciones (--allow-unlabeled) para etiquetar clases no presentes en COCO (ej. shoe).
  - Filtra frames casi repetidos cuando el robot esta quieto (--min-frame-diff).
=========================================================================================
"""

from __future__ import annotations

import argparse
import json
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import cv2

from dataset_schema import (
    ensure_yolo_dirs,
    frame_mean_diff,
    load_class_schema,
    load_teacher_model,
    resolve_source_class_map,
    write_data_yaml,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Recolector por Sesion y Auto-Etiquetador YOLO para Robot Carrito")
    parser.add_argument("--source", type=str, default="0", help="Indice de camara (0), URL RTSP/HTTP o archivo de video")
    parser.add_argument("--output-dir", type=str, default="./datasets/raw/robot_captures",
                        help="Directorio raiz donde se guardan las sesiones capturadas")
    parser.add_argument("--session-id", type=str, default=None,
                        help="Nombre de sesion (por defecto session_YYYYMMDD_HHMMSS)")
    parser.add_argument("--preset", type=str, default="indoor", choices=["indoor", "person"],
                        help="Conjunto de clases: 'indoor' (14 clases canonicas con shoe/leg/hand) o 'person'")
    parser.add_argument("--classes", type=int, nargs="*", default=None,
                        help="Lista opcional de IDs COCO para auto-etiquetar")
    parser.add_argument("--weights", type=str, default="yolov8s-worldv2.pt",
                        help="Pesos del modelo maestro (yolov8s-worldv2.pt detecta shoe/leg/hand; o yolo11l.pt)")
    parser.add_argument("--open-vocab", action="store_true",
                        help="Forzar modo open-vocabulary YOLOWorld (automatico si --weights contiene 'world')")
    parser.add_argument("--no-auto-label", action="store_true",
                        help="Capturar imagenes crudas sin modelo de auto-etiquetado")
    parser.add_argument("--allow-unlabeled", action="store_true",
                        help="Permitir guardar frames aunque el modelo no detecte nada")
    parser.add_argument("--conf-thresh", type=float, default=0.30, help="Umbral de confianza para auto-etiquetado")
    parser.add_argument("--interval", type=float, default=0.5, help="Intervalo minimo en segundos en modo auto")
    parser.add_argument("--save-empty-every", type=int, default=10,
                        help="En modo auto, guardar 1 frame negativo de fondo cada N capturas (0 = desactivado)")
    parser.add_argument("--min-frame-diff", type=float, default=4.0,
                        help="Diferencia minima promedio [0..255] respecto al ultimo frame guardado (0 = sin filtro)")
    parser.add_argument("--img-size", type=int, default=640, help="Ancho objetivo de captura (altura proporcional 4:3)")
    parser.add_argument("--camera-height-cm", type=float, default=15.0, help="Altura de camara en el robot (metadata)")
    parser.add_argument("--tilt-deg", type=float, default=-10.0, help="Inclinacion de camara en grados (metadata)")
    parser.add_argument("--lighting", type=str, default="indoor", help="Etiqueta de iluminacion (dia/noche/artificial)")
    return parser.parse_args()


def _resolve_model_mapping(model_names: object, preset: str, custom_coco_ids: Optional[List[int]],
                           schema: dict) -> Tuple[Dict[int, int], Dict[int, str]]:
    if preset == "person" and not custom_coco_ids:
        return {0: 0}, {0: "person"}
    if custom_coco_ids:
        coco_to_canon = schema["coco_id_to_canonical"]
        mapping = {cid: coco_to_canon[cid] for cid in custom_coco_ids if cid in coco_to_canon}
        return mapping, schema["names"]
    mapping = resolve_source_class_map(model_names, schema, strict=False)
    return mapping, schema["names"]


def should_keep_frame(frame, last_saved_frame, min_frame_diff: float) -> bool:
    """Reject near-duplicate frames when the robot is stationary."""
    if last_saved_frame is None or min_frame_diff <= 0.0:
        return True
    return frame_mean_diff(frame, last_saved_frame) >= min_frame_diff


def save_sample(
    img_dir: Path,
    lbl_dir: Path,
    session_id: str,
    frame,
    bboxes: List[Tuple[int, float, float, float, float]],
    sample_idx: int,
) -> Tuple[Path, Path]:
    """Persist one frame and its YOLO label file (empty file for background frames)."""
    ts_ms = int(time.time() * 1000)
    stem = f"{session_id}__f{sample_idx:05d}_{ts_ms}"
    img_path = img_dir / f"{stem}.jpg"
    lbl_path = lbl_dir / f"{stem}.txt"

    cv2.imwrite(str(img_path), frame)
    with open(lbl_path, "w", encoding="utf-8") as f:
        for cls_id, xc, yc, bw, bh in bboxes:
            f.write(f"{cls_id} {xc:.6f} {yc:.6f} {bw:.6f} {bh:.6f}\n")
    return img_path, lbl_path


def main() -> None:
    args = parse_args()
    schema = load_class_schema()
    session_id = args.session_id or f"session_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    session_dir = Path(args.output_dir) / session_id
    ensure_yolo_dirs(session_dir, splits=("train",))
    train_img_dir = session_dir / "images" / "train"
    train_lbl_dir = session_dir / "labels" / "train"

    active_names = {0: "person"} if (args.preset == "person" and not args.classes) else schema["names"]
    write_data_yaml(session_dir, active_names, has_test=False)

    auto_model = None
    use_open_vocab = False
    src_to_canon: Dict[int, int] = {}
    if not args.no_auto_label:
        print(f"[AUTO-LABEL] Cargando modelo maestro {args.weights}...")
        auto_model, use_open_vocab = load_teacher_model(
            args.weights, schema, open_vocab=(args.open_vocab and args.preset != "person")
        )
        src_to_canon, active_names = _resolve_model_mapping(
            auto_model.names, args.preset, args.classes, schema
        )

    session_meta = {
        "session_id": session_id,
        "source_type": "robot",
        "camera_height_cm": args.camera_height_cm,
        "tilt_deg": args.tilt_deg,
        "lighting": args.lighting,
        "preset": args.preset,
        "weights": None if args.no_auto_label else args.weights,
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }
    (session_dir / "session_meta.json").write_text(json.dumps(session_meta, indent=2), encoding="utf-8")
    (session_dir / "ingest_meta.json").write_text(
        json.dumps({"source_type": "robot", "session_id": session_id}, indent=2),
        encoding="utf-8",
    )

    source = int(args.source) if args.source.isdigit() else args.source
    cap = cv2.VideoCapture(source)
    if not cap.isOpened():
        print(f"[ERROR] No se pudo abrir la camara/fuente: {args.source}")
        print("  Verifica permisos en Linux: sudo chmod 666 /dev/video0 o tu conexion.")
        return

    cap.set(cv2.CAP_PROP_FRAME_WIDTH, args.img_size)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, int(round(args.img_size * 0.75)))
    cap.set(cv2.CAP_PROP_FPS, 30)

    print("\n" + "=" * 72)
    print(f" RECOLECTOR POR SESION: {session_id}")
    print(f"  Destino: {session_dir.resolve()}")
    print("  - 's': Guardar captura manual (con etiquetas o vacia si --allow-unlabeled)")
    print("  - 'b': Guardar muestra negativa/fondo explicita (.txt vacio)")
    print("  - 'a': Activar / Desactivar captura automatica")
    print("  - 'q' / ESC: Finalizar sesion")
    print("=" * 72 + "\n")

    saved_count = 0
    bg_count = 0
    auto_capture_active = False
    last_capture_time = time.time()
    last_saved_frame = None
    auto_empty_counter = 0

    while True:
        ret, frame = cap.read()
        if not ret:
            print("[WARN] Cuadro vacio o fin de la transmision.")
            break

        h_orig, w_orig = frame.shape[:2]
        display_frame = frame.copy()
        bboxes: List[Tuple[int, float, float, float, float]] = []

        if auto_model is not None and src_to_canon:
            predict_kwargs = {"conf": args.conf_thresh, "verbose": False}
            if not use_open_vocab:
                predict_kwargs["classes"] = sorted(src_to_canon.keys())
            results = auto_model(frame, **predict_kwargs)[0]
            for box in results.boxes:
                src_id = int(box.cls[0].item())
                canon_id = src_to_canon.get(src_id)
                if canon_id is None:
                    continue
                label_name = active_names.get(canon_id, f"cls_{canon_id}")
                x1, y1, x2, y2 = box.xyxy[0].tolist()
                conf = float(box.conf[0])
                xc = ((x1 + x2) * 0.5) / w_orig
                yc = ((y1 + y2) * 0.5) / h_orig
                bw = (x2 - x1) / w_orig
                bh = (y2 - y1) / h_orig
                bboxes.append((canon_id, xc, yc, bw, bh))
                cv2.rectangle(display_frame, (int(x1), int(y1)), (int(x2), int(y2)), (0, 255, 0), 2)
                cv2.putText(display_frame, f"{label_name}: {conf:.2f}", (int(x1), max(14, int(y1) - 8)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)

        save_mode: Optional[str] = None
        now = time.time()
        if auto_capture_active and (now - last_capture_time >= args.interval):
            if bboxes or args.allow_unlabeled or args.no_auto_label:
                save_mode = "auto"
                last_capture_time = now
            else:
                auto_empty_counter += 1
                if args.save_empty_every > 0 and (auto_empty_counter % args.save_empty_every) == 0:
                    save_mode = "background"
                    last_capture_time = now

        status_text = f"Sesion: {session_id} | Capturas: {saved_count} (Fondo: {bg_count}) | Auto: {'ON' if auto_capture_active else 'OFF'}"
        cv2.putText(display_frame, status_text, (16, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 255), 2)
        cv2.putText(display_frame, "s: Guardar | b: Fondo | a: Auto | q: Salir", (16, 54),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.48, (210, 210, 210), 1)

        cv2.imshow("Dataset Collector - Robot Carrito", display_frame)
        key = cv2.waitKey(1) & 0xFF

        if key == ord("s"):
            save_mode = "manual"
        elif key == ord("b"):
            save_mode = "background"
        elif key == ord("a"):
            auto_capture_active = not auto_capture_active
            print(f"[MODO] Captura automatica: {'ACTIVADA' if auto_capture_active else 'DESACTIVADA'}")
        elif key == ord("q") or key == 27:
            break

        if save_mode is not None:
            if save_mode == "auto" and not should_keep_frame(frame, last_saved_frame, args.min_frame_diff):
                continue
            boxes_to_write = [] if save_mode == "background" else bboxes
            if not boxes_to_write and save_mode == "manual" and not (args.allow_unlabeled or args.no_auto_label):
                print("[SKIP] Sin detecciones (usa 'b' para fondo o --allow-unlabeled para objetos como shoe).")
                continue
            img_path, _ = save_sample(
                train_img_dir, train_lbl_dir, session_id, frame, boxes_to_write, saved_count + 1
            )
            last_saved_frame = frame.copy()
            saved_count += 1
            if not boxes_to_write:
                bg_count += 1
            print(f"[{save_mode.upper()}] #{saved_count}: {img_path.name} ({len(boxes_to_write)} cajas)")

    cap.release()
    cv2.destroyAllWindows()
    print("\n" + "=" * 72)
    print(f"[COMPLETADO] Sesion '{session_id}' guardada: {saved_count} muestras ({bg_count} de fondo).")
    print(f"  Siguiente paso (auditar y combinar con datasets publicos):")
    print(f"    python3 software/ai_training/training/dataset_manager.py audit --data-dir {session_dir}")
    print("=" * 72 + "\n")


if __name__ == "__main__":
    main()
