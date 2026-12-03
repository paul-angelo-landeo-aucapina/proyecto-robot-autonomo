#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
=========================================================================================
MODULO 1: RECOLECTOR Y AUTO-ETIQUETADOR DE DATASET PARA ROBOT CARRITO (LINUX / UBUNTU)
Proyecto: Robot Movil Autonomo con Deteccion de Personas (YOLO + ESP32)
=========================================================================================
Funcion:
  - Adquiere imagenes desde camara USB (/dev/video0), CSI o stream RTSP/HTTP (ESP32-CAM).
  - Incluye modo de AUTO-ETIQUETADO inteligente con YOLOv8/v11 preentrenado (COCO)
    para capturar especificamente personas desde la perspectiva rasante del robot (10-20 cm de altura).
  - Genera la estructura estandar YOLOv8/v11 lista para entrenamiento:
      dataset/
      ├── images/ [train, val]
      ├── labels/ [train, val]
      └── data.yaml
=========================================================================================
"""

import os
import sys
import cv2
import time
import yaml
import argparse
from pathlib import Path
from ultralytics import YOLO

REPO_ROOT = Path(__file__).resolve().parents[3]

INDOOR_COCO_CLASSES = {
    0: "person",
    24: "backpack",
    28: "suitcase",
    39: "bottle",
    56: "chair",
    57: "couch",
    58: "potted_plant",
    59: "bed",
    60: "dining_table",
    62: "tv",
    63: "laptop",
}


def parse_args():
    parser = argparse.ArgumentParser(description="Recolector y Auto-Etiquetador YOLO para Robot Carrito")
    parser.add_argument("--source", type=str, default="0", help="Índice de cámara (0 laptop, 1 USB), URL RTSP/HTTP del robot o video")
    parser.add_argument("--output-dir", type=str, default=str(REPO_ROOT / "dataset_indoor"), help="Directorio destino del dataset")
    parser.add_argument("--preset", type=str, default="indoor", choices=["indoor", "person"],
                        help="Conjunto de clases: 'indoor' (11 clases con sillas/mesas/personas) o 'person'")
    parser.add_argument("--classes", type=int, nargs="*", default=None, help="Lista opcional de IDs COCO para auto-etiquetar")
    parser.add_argument("--weights", type=str, default="yolo11n.pt", help="Pesos base para auto-etiquetado")
    parser.add_argument("--val-split", type=float, default=0.2, help="Proporcion para conjunto de validacion (0.2 = 20%%)")
    parser.add_argument("--auto-label", action="store_true", default=True, help="Auto-etiquetar detecciones con YOLO preentrenado")
    parser.add_argument("--conf-thresh", type=float, default=0.55, help="Umbral de confianza para auto-etiquetado")
    parser.add_argument("--interval", type=float, default=0.5, help="Intervalo en segundos entre capturas automaticas (0 = manual con tecla 's')")
    parser.add_argument("--img-size", type=int, default=640, help="Resolucion de guardado")
    return parser.parse_args()


def resolve_target_classes(preset: str, custom_classes):
    if custom_classes:
        return {cid: INDOOR_COCO_CLASSES.get(cid, f"class_{cid}") for cid in custom_classes}
    if preset == "person":
        return {0: "person"}
    return dict(INDOOR_COCO_CLASSES)


def setup_dataset_structure(base_dir: Path, coco_to_name: dict):
    dirs = [
        base_dir / "images" / "train",
        base_dir / "images" / "val",
        base_dir / "labels" / "train",
        base_dir / "labels" / "val",
    ]
    for d in dirs:
        d.mkdir(parents=True, exist_ok=True)

    # Dense sequential indices [0..N-1] required by YOLO trainers; names match VisionDetector
    ordered_coco_ids = sorted(coco_to_name.keys())
    coco_to_local = {cid: idx for idx, cid in enumerate(ordered_coco_ids)}
    names_map = {idx: coco_to_name[cid] for idx, cid in enumerate(ordered_coco_ids)}

    data_yaml_content = {
        'path': '.',
        'train': 'images/train',
        'val': 'images/val',
        'nc': len(ordered_coco_ids),
        'names': names_map,
    }
    yaml_path = base_dir / "data.yaml"
    with open(yaml_path, 'w') as f:
        yaml.dump(data_yaml_content, f, default_flow_style=False, sort_keys=False)
    print(f"[DATASET] Archivo de configuracion creado en: {yaml_path} (clases={len(ordered_coco_ids)})")
    return dirs, coco_to_local


def main():
    args = parse_args()
    base_dir = Path(args.output_dir).expanduser().resolve()
    target_classes = resolve_target_classes(args.preset, args.classes)
    dirs, coco_to_local = setup_dataset_structure(base_dir, target_classes)
    train_img_dir, val_img_dir, train_lbl_dir, val_lbl_dir = dirs

    # Inicializar modelo de auto-etiquetado si esta activo
    auto_model = None
    if args.auto_label:
        print(f"[AUTO-LABEL] Cargando pesos preentrenados {args.weights} para auto-etiquetado...")
        weights = Path(args.weights).expanduser()
        if not weights.is_absolute():
            candidate = Path.cwd() / weights
            weights = candidate if candidate.is_file() else REPO_ROOT / weights
        if not weights.is_file():
            raise FileNotFoundError(f"No se encontró el modelo para auto-etiquetar: {weights}")
        auto_model = YOLO(str(weights))

    # Iniciar captura de video
    source = int(args.source) if args.source.isdigit() else args.source
    if isinstance(source, int) and sys.platform == "win32":
        cap = cv2.VideoCapture(source, cv2.CAP_DSHOW)
    else:
        cap = cv2.VideoCapture(source)
    if not cap.isOpened():
        print(f"[ERROR] No se pudo abrir la camara/fuente: {args.source}")
        print("  Verifica los permisos en Linux: sudo chmod 666 /dev/video0 o tu conexion.")
        return

    # Ajustes recomendados para camara USB en Linux
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    cap.set(cv2.CAP_PROP_FPS, 30)

    print("\n" + "="*70)
    print(" INICIALIZANDO RECOLECCION DE DATASET (PERSPECTIVA ROBOT CARRITO)")
    print("  - Tecla 's': Guardar captura manual actual con su etiqueta.")
    print("  - Tecla 'a': Activar / Desactivar guardado continuo automatico.")
    print("  - Tecla 'q' o 'ESC': Finalizar y guardar dataset.")
    print("="*70 + "\n")

    saved_count = 0
    auto_capture_active = False
    last_capture_time = time.time()
    frame_idx = 0

    while True:
        ret, frame = cap.read()
        if not ret:
            print("[WARN] Cuadro vacio o fin de la transmision.")
            break

        frame_idx += 1
        h_orig, w_orig = frame.shape[:2]
        display_frame = frame.copy()
        bboxes = []

        # Deteccion de clases objetivo en COCO
        if auto_model is not None:
            results = auto_model(frame, classes=sorted(target_classes.keys()), conf=args.conf_thresh, verbose=False)[0]
            for box in results.boxes:
                coco_id = int(box.cls[0].item())
                local_id = coco_to_local.get(coco_id)
                if local_id is None:
                    continue
                label_name = target_classes.get(coco_id, f"cls_{coco_id}")

                # Coordenadas en pixeles
                x1, y1, x2, y2 = box.xyxy[0].tolist()
                conf = float(box.conf[0])

                # Formato YOLO normalizado: [class_id, x_center, y_center, width, height]
                xc = ((x1 + x2) / 2.0) / w_orig
                yc = ((y1 + y2) / 2.0) / h_orig
                w_norm = (x2 - x1) / w_orig
                h_norm = (y2 - y1) / h_orig
                bboxes.append((local_id, xc, yc, w_norm, h_norm))

                # Dibujar en pantalla de visualizacion
                cv2.rectangle(display_frame, (int(x1), int(y1)), (int(x2), int(y2)), (0, 255, 0), 2)
                cv2.putText(display_frame, f"{label_name}: {conf:.2f}", (int(x1), int(y1) - 10),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)

        # Logica de guardado automatico / manual
        save_current = False
        current_time = time.time()

        if auto_capture_active and (current_time - last_capture_time >= args.interval):
            if len(bboxes) > 0:  # Guardar solo si hay persona detectada
                save_current = True
                last_capture_time = current_time

        # Dibujar informacion de estado
        status_text = f"Capturas: {saved_count} | Auto: {'ON' if auto_capture_active else 'OFF'}"
        cv2.putText(display_frame, status_text, (20, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
        cv2.putText(display_frame, "s: Guardar | a: Toggle Auto | q: Salir", (20, 60),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200, 200, 200), 1)

        cv2.imshow("Dataset Collector - Robot Carrito", display_frame)
        key = cv2.waitKey(1) & 0xFF

        if key == ord('s'):
            save_current = True
        elif key == ord('a'):
            auto_capture_active = not auto_capture_active
            print(f"[MODO] Captura automatica: {'ACTIVADA' if auto_capture_active else 'DESACTIVADA'}")
        elif key == ord('q') or key == 27:
            break

        if save_current and len(bboxes) > 0:
            is_val = (saved_count % int(1.0 / args.val_split)) == 0 if args.val_split > 0 else False
            target_img_dir = val_img_dir if is_val else train_img_dir
            target_lbl_dir = val_lbl_dir if is_val else train_lbl_dir

            timestamp_str = f"robot_cam_{int(time.time()*1000)}"
            img_filename = f"{timestamp_str}.jpg"
            lbl_filename = f"{timestamp_str}.txt"

            # Guardar imagen
            cv2.imwrite(str(target_img_dir / img_filename), frame)

            # Guardar anotacion formato YOLO
            with open(target_lbl_dir / lbl_filename, 'w') as f:
                for cls_id, xc, yc, bw, bh in bboxes:
                    f.write(f"{cls_id} {xc:.6f} {yc:.6f} {bw:.6f} {bh:.6f}\n")

            saved_count += 1
            split_tag = "VAL" if is_val else "TRAIN"
            print(f"[{split_tag}] Guardada muestra #{saved_count}: {img_filename} ({len(bboxes)} personas)")

    cap.release()
    cv2.destroyAllWindows()
    print("\n" + "="*70)
    print(f"[COMPLETADO] Recoleccion finalizada con exito.")
    print(f"  Total muestras capturadas: {saved_count}")
    print(f"  Ruta del dataset: {base_dir.resolve()}")
    print(f"  Archivo de entrenamiento: {base_dir / 'data.yaml'}")
    print("="*70 + "\n")

if __name__ == "__main__":
    main()
