#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
=========================================================================================
NODO DE VISION EMBEBIDA PARA RASPBERRY PI ZERO 2 W + CAMARA CSI-2 + ToF FRONTAL/TRASERO
Proyecto: Robot Movil Autonomo 2WD (Chasis MDF 14.9 cm + Placa AJV-PiZero v3.1)
=========================================================================================
Protocolo con DOIT ESP32 (UART2 /dev/serial0 @ 115200 baudios):
  - Envia: CMD:<linear_pwm>,<steer_pwm>\n
    donde main.cpp aplica: leftPwm = lin - steer, rightPwm = lin + steer
    => steer > 0 gira a la IZQUIERDA (CCW), steer < 0 gira a la DERECHA (CW).
  - Recibe: TEL:<front_mm>,<rear_mm>,<hdg_deg>,<vbat_v>,<mic_pct>,...\n
=========================================================================================
"""

import argparse
import time
import threading
import numpy as np

try:
    import serial
except ImportError:
    serial = None

try:
    import cv2
except ImportError:
    cv2 = None


class CSICameraStream:
    """Captura desacoplada compatible con Picamera2 (CSI-2 en RPi OS) o V4L2 OpenCV."""

    def __init__(self, src="0", width=320, height=240, use_picamera2=True):
        self.width = width
        self.height = height
        self.picam2 = None
        self.cap = None
        self.frame = None
        self.grabbed = False
        self.running = False
        self.lock = threading.Lock()

        if use_picamera2:
            try:
                from picamera2 import Picamera2

                self.picam2 = Picamera2()
                cfg = self.picam2.create_video_configuration(
                    main={"size": (width, height), "format": "RGB888"}
                )
                self.picam2.configure(cfg)
                self.picam2.start()
                arr = self.picam2.capture_array()
                self.frame = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR) if cv2 is not None else arr
                self.grabbed = True
                print(f"[OK] Camara CSI-2 inicializada via Picamera2 ({width}x{height})")
            except Exception as exc:
                print(f"[INFO] Picamera2 no disponible ({exc}); usando V4L2 OpenCV...")
                self.picam2 = None

        if self.picam2 is None:
            if cv2 is None:
                raise RuntimeError("Se requiere opencv-python o picamera2 para capturar video.")
            src_val = int(src) if str(src).isdigit() else str(src)
            self.cap = cv2.VideoCapture(src_val)
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
            self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            self.grabbed, self.frame = self.cap.read()

    def start(self):
        self.running = True
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()
        return self

    def _loop(self):
        while self.running:
            if self.picam2 is not None:
                arr = self.picam2.capture_array()
                frm = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR) if cv2 is not None else arr
                ok = True
            elif self.cap is not None:
                ok, frm = self.cap.read()
            else:
                ok, frm = False, None

            if ok and frm is not None:
                with self.lock:
                    self.grabbed = ok
                    self.frame = frm
            time.sleep(0.008)

    def read(self):
        with self.lock:
            frm = self.frame.copy() if self.frame is not None else None
            ok = self.grabbed
        return ok, frm

    def stop(self):
        self.running = False
        if hasattr(self, "thread") and self.thread.is_alive():
            self.thread.join(timeout=1.0)
        if self.picam2 is not None:
            self.picam2.stop()
        if self.cap is not None:
            self.cap.release()


class ForwardVisualServoController:
    """
    Controlador Visual Servoing (PD) para camara fija elevada (-10 deg hacia adelante):
      - Convencion consistente con ESP32 main.cpp:
          leftPwm = lin - steer, rightPwm = lin + steer
          => persona a la derecha (err_x > 0) debe producir steer < 0 (girar a la derecha).
      - Respeta distancia minima frontal y trasera reportada por los sensores ToF VL53L0X.
    """

    def __init__(self, target_h_ratio=0.58, min_front_standoff_mm=220, min_rear_mm=100):
        self.target_h_ratio = target_h_ratio
        self.min_front_standoff_mm = min_front_standoff_mm
        self.min_rear_mm = min_rear_mm
        self.kp_steer = 135.0
        self.kd_steer = 30.0
        self.kp_dist = 190.0
        self.min_motor_pwm = 105
        self.prev_err_x = 0.0

    def compute(self, bbox, img_w, img_h, dt, dist_front_mm=2000, dist_rear_mm=2000):
        if bbox is None:
            self.prev_err_x = 0.0
            return 0, 0

        x1, y1, x2, y2 = bbox
        cx = (x1 + x2) * 0.5
        bh = max(1.0, (y2 - y1))

        # err_x > 0 si la persona esta a la derecha -> steer < 0 (CW / derecha)
        err_x = (cx - (img_w * 0.5)) / (img_w * 0.5)
        d_err_x = (err_x - self.prev_err_x) / max(0.01, dt)
        self.prev_err_x = err_x

        steer_pwm = -int(np.clip(self.kp_steer * err_x + self.kd_steer * d_err_x, -140, 140))
        if abs(err_x) < 0.06:
            steer_pwm = 0

        h_ratio = bh / float(img_h)
        err_dist = self.target_h_ratio - h_ratio
        if abs(err_dist) < 0.06:
            lin_pwm = 0
        else:
            align_factor = max(0.0, 1.0 - abs(err_x) * 1.1)
            lin_pwm = int(np.clip(self.kp_dist * err_dist * align_factor, -140, 175))
            if 0 < abs(lin_pwm) < self.min_motor_pwm:
                lin_pwm = self.min_motor_pwm if lin_pwm > 0 else -self.min_motor_pwm

        if lin_pwm == 0 and 15 < abs(steer_pwm) < self.min_motor_pwm:
            steer_pwm = self.min_motor_pwm if steer_pwm > 0 else -self.min_motor_pwm

        if lin_pwm > 0 and dist_front_mm < self.min_front_standoff_mm:
            lin_pwm = 0
        elif lin_pwm < 0 and dist_rear_mm < self.min_rear_mm:
            lin_pwm = 0

        return lin_pwm, steer_pwm


def parse_esp32_telemetry(ser, dist_front_mm: int, dist_rear_mm: int):
    """Lee tramas TEL:<front_mm>,<rear_mm>,... enviadas por el ESP32 sin bloquear."""
    if ser is None or not ser.is_open or ser.in_waiting <= 0:
        return dist_front_mm, dist_rear_mm
    try:
        lines = ser.read(ser.in_waiting).decode("ascii", errors="ignore").splitlines()
        for ln in lines:
            if ln.startswith("TEL:"):
                parts = ln[4:].split(",")
                if len(parts) >= 2:
                    dist_front_mm = int(float(parts[0]))
                    dist_rear_mm = int(float(parts[1]))
    except Exception:
        pass
    return dist_front_mm, dist_rear_mm


def resolve_person_class_id(model_names, fallback_id=0):
    if isinstance(model_names, dict):
        for cid, name in model_names.items():
            if str(name).strip().lower() in ("person", "persona"):
                return int(cid)
    return fallback_id


def parse_args():
    parser = argparse.ArgumentParser(description="Nodo de Vision RPi Zero 2 W (Camara Fija + ToF Frontal/Trasero)")
    parser.add_argument("--model", type=str, default="yolo11n_ncnn_model", help="Ruta al modelo NCNN / ONNX / PT")
    parser.add_argument("--imgsz", type=int, default=256, help="Resolucion de inferencia (256 o 320 para Pi Zero 2 W)")
    parser.add_argument("--conf", type=float, default=0.45, help="Umbral de confianza de deteccion")
    parser.add_argument("--target-class", type=int, default=0, help="ID de clase COCO a seguir (0 = person)")
    parser.add_argument("--port", type=str, default="/dev/serial0", help="Puerto UART hacia DOIT ESP32 (GPIO14/15)")
    parser.add_argument("--baud", type=int, default=115200, help="Baudrate UART2")
    parser.add_argument("--camera", type=str, default="0", help="Indice de camara V4L2 si no se usa Picamera2")
    parser.add_argument("--no-picam2", action="store_true", help="Forzar captura V4L2 estandar")
    parser.add_argument("--show", action="store_true", help="Mostrar ventana OpenCV (solo con monitor/X11)")
    parser.add_argument("--dry-run", action="store_true", help="Validar controlador sin abrir puerto serie ni camara")
    return parser.parse_args()


def main():
    args = parse_args()
    if args.dry_run:
        ctrl = ForwardVisualServoController()
        lin_r, steer_r = ctrl.compute((200, 80, 260, 160), 320, 240, 0.1, dist_front_mm=450, dist_rear_mm=800)
        lin_obs, steer_obs = ctrl.compute((130, 80, 190, 160), 320, 240, 0.1, dist_front_mm=150, dist_rear_mm=800)
        print(f"[DRY-RUN OK] Persona derecha: CMD:{lin_r},{steer_r} | Obstaculo ToF: CMD:{lin_obs},{steer_obs}")
        return

    from ultralytics import YOLO

    ser = None
    if serial is not None:
        try:
            ser = serial.Serial(args.port, args.baud, timeout=0.02)
            print(f"[OK] Enlace UART abierto en {args.port} @ {args.baud} bps")
        except Exception as exc:
            print(f"[WARN] No se pudo abrir {args.port} ({exc}). Ejecutando en modo simulacion local.")

    model = YOLO(args.model, task="detect")
    target_cls = resolve_person_class_id(getattr(model, "names", None), args.target_class)
    cam = CSICameraStream(src=args.camera, width=320, height=240, use_picamera2=not args.no_picam2).start()
    controller = ForwardVisualServoController()

    dist_front_mm, dist_rear_mm = 2000, 2000
    last_t = time.time()
    try:
        while True:
            dist_front_mm, dist_rear_mm = parse_esp32_telemetry(ser, dist_front_mm, dist_rear_mm)

            ok, frame = cam.read()
            if not ok or frame is None:
                time.sleep(0.02)
                continue

            now = time.time()
            dt = max(0.01, now - last_t)
            last_t = now

            results = model.predict(
                frame,
                imgsz=args.imgsz,
                conf=args.conf,
                classes=[target_cls],
                verbose=False,
            )

            best_bbox = None
            best_area = 0.0
            if results and len(results[0].boxes) > 0:
                for box in results[0].boxes:
                    x1, y1, x2, y2 = box.xyxy[0].cpu().numpy()
                    area = (x2 - x1) * (y2 - y1)
                    if area > best_area:
                        best_area = area
                        best_bbox = (x1, y1, x2, y2)

            h, w = frame.shape[:2]
            lin_pwm, steer_pwm = controller.compute(best_bbox, w, h, dt, dist_front_mm, dist_rear_mm)
            packet = f"CMD:{lin_pwm},{steer_pwm}\n"

            if ser is not None and ser.is_open:
                ser.write(packet.encode("ascii"))

            if args.show and cv2 is not None:
                if best_bbox is not None:
                    x1, y1, x2, y2 = [int(v) for v in best_bbox]
                    cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
                cv2.putText(frame, f"CMD:{lin_pwm},{steer_pwm} ToF:{dist_front_mm}/{dist_rear_mm}mm",
                            (8, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 255), 1)
                cv2.imshow("RPi Zero 2 W Vision + ToF", frame)
                if (cv2.waitKey(1) & 0xFF) in (ord("q"), 27):
                    break

    except KeyboardInterrupt:
        print("\n[INFO] Deteniendo nodo de vision RPi Zero 2 W...")
    finally:
        if ser is not None and ser.is_open:
            ser.write(b"CMD:0,0\n")
            ser.close()
        cam.stop()
        if args.show and cv2 is not None:
            cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
