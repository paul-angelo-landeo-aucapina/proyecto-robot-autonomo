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
import cv2
import time
import yaml
import argparse
from pathlib import Path
from ultralytics import YOLO

def parse_args():
    parser = argparse.ArgumentParser(description="Recolector y Auto-Etiquetador YOLO para Robot Carrito")
    parser.add_argument("--source", type=str, default="0", help="Indice de camara (0 para /dev/video0), URL RTSP/HTTP o archivo de video")
    parser.add_argument("--output-dir", type=str, default="./dataset_personas", help="Directorio destino del dataset")
    parser.add_argument("--val-split", type=float, default=0.2, help="Proporcion para conjunto de validacion (0.2 = 20%)")
    parser.add_argument("--auto-label", action="store_true", default=True, help="Auto-etiquetar detecciones de personas con YOLO preentrenado")
    parser.add_argument("--conf-thresh", type=float, default=0.55, help="Umbral de confianza para auto-etiquetado")
    parser.add_argument("--interval", type=float, default=0.5, help="Intervalo en segundos entre capturas automaticas (0 = manual con tecla 's')")
    parser.add_argument("--img-size", type=int, default=640, help="Resolucion de guardado")
    return parser.parse_args()

def setup_dataset_structure(base_dir: Path):
    dirs = [
        base_dir / "images" / "train",
        base_dir / "images" / "val",
        base_dir / "labels" / "train",
        base_dir / "labels" / "val",
    ]
    for d in dirs:
        d.mkdir(parents=True, exist_ok=True)
    
    # Crear archivo data.yaml
    data_yaml_content = {
        'path': str(base_dir.resolve()),
        'train': 'images/train',
        'val': 'images/val',
        'nc': 1,
        'names': ['person']
    }
    yaml_path = base_dir / "data.yaml"
    with open(yaml_path, 'w') as f:
        yaml.dump(data_yaml_content, f, default_flow_style=False)
    print(f"[DATASET] Archivo de configuracion creado en: {yaml_path}")
    return dirs

def main():
    args = parse_args()
    base_dir = Path(args.output_dir)
    train_img_dir, val_img_dir, train_lbl_dir, val_lbl_dir = setup_dataset_structure(base_dir)

    # Inicializar modelo de auto-etiquetado si esta activo
    auto_model = None
    if args.auto_label:
        print("[AUTO-LABEL] Cargando pesos preentrenados YOLOv8n para auto-etiquetado...")
        auto_model = YOLO("yolov8n.pt")

    # Iniciar captura de video
    source = int(args.source) if args.source.isdigit() else args.source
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

        # Deteccion de personas (clase 0 en COCO)
        if auto_model is not None:
            results = auto_model(frame, classes=[0], conf=args.conf_thresh, verbose=False)[0]
            for box in results.boxes:
                # Coordenadas en pixeles
                x1, y1, x2, y2 = box.xyxy[0].tolist()
                conf = float(box.conf[0])
                
                # Formato YOLO normalizado: [class_id, x_center, y_center, width, height]
                xc = ((x1 + x2) / 2.0) / w_orig
                yc = ((y1 + y2) / 2.0) / h_orig
                w_norm = (x2 - x1) / w_orig
                h_norm = (y2 - y1) / h_orig
                bboxes.append((0, xc, yc, w_norm, h_norm))

                # Dibujar en pantalla de visualizacion
                cv2.rectangle(display_frame, (int(x1), int(y1)), (int(x2), int(y2)), (0, 255, 0), 2)
                cv2.putText(display_frame, f"Persona: {conf:.2f}", (int(x1), int(y1) - 10),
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
