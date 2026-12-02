#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
=========================================================================================
MODULO 4: PERCEPCION YOLO + CAMARA + FUSION DE SEGURIDAD ToF EN TIEMPO REAL
Proyecto: Robot Movil Autonomo - Deteccion de Personas y Evasion de Obstaculos
=========================================================================================
Caracteristicas:
  1. Captura desacoplada (Zero-Buffer): soporta camara USB (/dev/video0), CSI-2 (Picamera2)
     y stream IP/RTSP (ESP32-CAM) sin retardo acumulativo.
  2. Inferencia YOLOv11/v8 (.pt, .onnx, _ncnn_model): deteccion de clase 'person' por nombre
     o ID de clase, compatible con modelos COCO y datasets personalizados.
  3. Visual Servoing PD con compensacion de zona muerta PWM para motores TT (TB6612FNG).
  4. Lectura bidireccional de telemetria ToF del ESP32 ($TELEM,... y TEL:...):
     - Muestra distancias ToF izquierda/derecha (o frontal/trasera) en el HUD.
     - Detiene avance lineal si ToF detecta obstaculo (< 180 mm o < 80 mm critico).
  5. Soporta protocolo '$YOLO,<lin>,<steer>,<det>' (robot_autonomo_yolo.ino) y
     'CMD:<lin>,<steer>' (firmware modular v3.2), ademas de ROS 2 /cmd_vel.
=========================================================================================
"""

import time
import threading
import argparse
import numpy as np
import cv2
from pathlib import Path
from ultralytics import YOLO

try:
    import serial
except ImportError:
    serial = None

HAS_ROS2 = False
try:
    import rclpy
    from rclpy.node import Node
    from geometry_msgs.msg import Twist
    from sensor_msgs.msg import Range
    HAS_ROS2 = True
except ImportError:
    pass


class ThreadedCamera:
    """Hilo independiente para capturar frames sin buffering ni latencia acumulada."""

    def __init__(self, src="0", width=640, height=480, use_picamera2=False):
        self.picam2 = None
        self.cap = None
        self.grabbed = False
        self.frame = None
        self.started = False
        self.read_lock = threading.Lock()

        if use_picamera2:
            try:
                from picamera2 import Picamera2

                self.picam2 = Picamera2()
                cfg = self.picam2.create_video_configuration(
                    main={"size": (width, height), "format": "RGB888"}
                )
                self.picam2.configure(cfg)
                self.picam2.start()
                self.frame = cv2.cvtColor(self.picam2.capture_array(), cv2.COLOR_RGB2BGR)
                self.grabbed = True
                print(f"[VISION] Camara CSI-2 activa via Picamera2 ({width}x{height})")
            except Exception as exc:
                print(f"[WARN] Picamera2 no disponible ({exc}); usando OpenCV VideoCapture...")
                self.picam2 = None

        if self.picam2 is None:
            src_val = int(src) if str(src).isdigit() else str(src)
            self.cap = cv2.VideoCapture(src_val)
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
            self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            self.grabbed, self.frame = self.cap.read()

    def is_opened(self):
        if self.picam2 is not None:
            return True
        return self.cap is not None and self.cap.isOpened()

    def start(self):
        if self.started:
            return self
        self.started = True
        self.thread = threading.Thread(target=self.update, args=(), daemon=True)
        self.thread.start()
        return self

    def update(self):
        while self.started:
            if self.picam2 is not None:
                arr = self.picam2.capture_array()
                frame = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
                grabbed = True
            elif self.cap is not None:
                grabbed, frame = self.cap.read()
            else:
                grabbed, frame = False, None

            if grabbed and frame is not None:
                with self.read_lock:
                    self.grabbed = grabbed
                    self.frame = frame
            time.sleep(0.005)

    def read(self):
        with self.read_lock:
            frame = self.frame.copy() if self.frame is not None else None
            grabbed = self.grabbed
        return grabbed, frame

    def stop(self):
        self.started = False
        if hasattr(self, "thread") and self.thread.is_alive():
            self.thread.join(timeout=1.0)
        if self.picam2 is not None:
            self.picam2.stop()
        if self.cap is not None:
            self.cap.release()


class VisualServoingController:
    """Controlador PD para guiar al robot diferencial hacia la persona detectada."""

    def __init__(self, target_height_ratio=0.60, kp_steer=135.0, kd_steer=30.0, kp_dist=185.0):
        self.target_height_ratio = target_height_ratio
        self.kp_steer = kp_steer
        self.kd_steer = kd_steer
        self.kp_dist = kp_dist

        self.prev_error_x = 0.0
        self.last_time = time.time()

        self.MAX_PWM = 220
        self.MIN_PWM = 105

    def reset(self):
        self.prev_error_x = 0.0
        self.last_time = time.time()

    def compute(self, bbox, frame_w, frame_h, dist_left_mm=2000, dist_right_mm=2000, tof_brake_mm=180):
        """
        Retorna (linear_pwm, steer_right_pos, error_x, current_h_ratio, tof_blocked):
          - linear_pwm: [0, 220]
          - steer_right_pos: [-115, +115] (>0 cuando persona esta a la derecha)
        """
        now = time.time()
        dt = max(now - self.last_time, 0.005)
        self.last_time = now

        x1, y1, x2, y2 = bbox
        cx = (x1 + x2) / 2.0
        box_h = max(1.0, y2 - y1)

        error_x = (cx - (frame_w / 2.0)) / (frame_w / 2.0)
        derivative_x = (error_x - self.prev_error_x) / dt
        self.prev_error_x = error_x

        steer = (self.kp_steer * error_x) + (self.kd_steer * derivative_x)
        steer = float(np.clip(steer, -115.0, 115.0))
        if abs(error_x) < 0.06:
            steer = 0.0

        current_h_ratio = box_h / float(frame_h)
        error_dist = self.target_height_ratio - current_h_ratio

        if error_dist > 0.05:
            alignment_factor = max(0.0, 1.0 - abs(error_x) * 1.2)
            linear_pwm = self.MIN_PWM + (self.kp_dist * error_dist * alignment_factor)
            linear_pwm = float(np.clip(linear_pwm, 0.0, self.MAX_PWM))
        else:
            linear_pwm = 0.0

        # Compensar zona muerta en giro sobre su propio eje cuando avance lineal es 0
        if linear_pwm == 0.0 and abs(steer) > 12.0 and abs(steer) < self.MIN_PWM:
            steer = float(self.MIN_PWM if steer > 0 else -self.MIN_PWM)

        min_tof = min(dist_left_mm, dist_right_mm)
        tof_blocked = min_tof < tof_brake_mm
        if tof_blocked:
            linear_pwm = 0.0

        return int(round(linear_pwm)), int(round(steer)), error_x, current_h_ratio, tof_blocked


def resolve_person_class_id(model_names):
    """Resuelve automaticamente el ID de clase 'person' en COCO o datasets propios."""
    if isinstance(model_names, dict):
        for cid, name in model_names.items():
            if str(name).strip().lower() in ("person", "persona"):
                return [int(cid)]
    elif isinstance(model_names, list):
        for cid, name in enumerate(model_names):
            if str(name).strip().lower() in ("person", "persona"):
                return [cid]
    return [0]


class YoloRobotTracker:
    def __init__(self, args):
        self.args = args
        print("\n" + "=" * 70)
        print(" INICIALIZANDO TRACKER VISUAL YOLO + SEGURIDAD ToF")
        print("=" * 70)

        weights_path = Path(args.weights)
        if not weights_path.exists():
            print(f"[WARN] No se encontro {weights_path}. Usando yolo11n.pt...")
            weights_path = Path("yolo11n.pt")
        print(f"[IA] Cargando modelo YOLO: {weights_path}")
        self.model = YOLO(str(weights_path), task="detect")
        self.target_classes = resolve_person_class_id(getattr(self.model, "names", None))
        print(f"[IA] Clase objetivo 'person' ID={self.target_classes}")

        print(f"[VISION] Abriendo camara/fuente: {args.source}")
        self.cam = ThreadedCamera(
            src=args.source,
            width=args.width,
            height=args.height,
            use_picamera2=args.picam2,
        )
        if not self.cam.is_opened():
            raise RuntimeError(f"No se pudo abrir la fuente de video: {args.source}")
        self.cam.start()
        time.sleep(0.5)

        self.controller = VisualServoingController(
            target_height_ratio=args.target_height,
            kp_steer=args.kp_steer,
            kd_steer=args.kd_steer,
            kp_dist=args.kp_dist,
        )

        self.ser = None
        if not args.no_serial:
            self.init_serial(args.port, args.baud)

        self.ros_node = None
        self.ros_pub = None
        self.dist_left_mm = 2000
        self.dist_right_mm = 2000
        self.esp_state = "N/A"
        self._rx_buf = ""

        if args.ros2 and HAS_ROS2:
            self.init_ros2()

        self.last_detection_time = 0.0
        self.TARGET_TIMEOUT = 1.0

    def init_serial(self, port, baud):
        if serial is None:
            print("[WARN] pyserial no esta instalado. Ejecutando sin enlace serial.")
            return
        try:
            self.ser = serial.Serial(port, baud, timeout=0.02)
            print(f"[SERIAL] Conectado con ESP32 en {port} @ {baud} bps.")
            time.sleep(1.5)
        except Exception as e:
            print(f"[WARN] No se pudo abrir puerto serie {port}: {e}")
            print("  -> Operando en modo visual sin enviar tramas al hardware.")
            self.ser = None

    def init_ros2(self):
        rclpy.init(args=None)
        self.ros_node = Node("yolo_person_tracker")
        self.ros_pub = self.ros_node.create_publisher(Twist, "/cmd_vel", 10)
        self.ros_node.create_subscription(Range, "/distance/left", self._on_ros_left, 10)
        self.ros_node.create_subscription(Range, "/distance/right", self._on_ros_right, 10)
        print("[ROS 2] Publicando en /cmd_vel y escuchando /distance/left, /distance/right")

    def _on_ros_left(self, msg):
        if np.isfinite(msg.range):
            self.dist_left_mm = int(msg.range * 1000.0)

    def _on_ros_right(self, msg):
        if np.isfinite(msg.range):
            self.dist_right_mm = int(msg.range * 1000.0)

    def poll_serial_telemetry(self):
        """Lee de forma no bloqueante tramas $TELEM,... o TEL:... enviadas por el ESP32."""
        if not (self.ser and self.ser.is_open and self.ser.in_waiting > 0):
            return
        try:
            chunk = self.ser.read(self.ser.in_waiting).decode("ascii", errors="ignore")
            self._rx_buf += chunk
            while "\n" in self._rx_buf:
                line, self._rx_buf = self._rx_buf.split("\n", 1)
                line = line.strip()
                if line.startswith("$TELEM,"):
                    parts = line.split(",")
                    if len(parts) >= 7:
                        self.esp_state = parts[2]
                        self.dist_left_mm = int(float(parts[5]))
                        self.dist_right_mm = int(float(parts[6]))
                elif line.startswith("TEL:"):
                    parts = line[4:].split(",")
                    if len(parts) >= 2:
                        self.esp_state = "PI_LINK"
                        self.dist_left_mm = int(float(parts[0]))
                        self.dist_right_mm = int(float(parts[1]))
        except Exception:
            pass

    def send_command(self, linear_pwm, steer_right_pos, detected=True):
        """Envia comando al ESP32 (protocolo yolo o cmd) y/o a ROS 2 /cmd_vel."""
        if self.ser and self.ser.is_open:
            if self.args.protocol == "cmd":
                # En firmware modular v3.2: left = lin - steer, right = lin + steer (+steer = CCW/Izq)
                steer_ccw = -int(steer_right_pos)
                packet = f"CMD:{int(linear_pwm)},{steer_ccw}\n" if detected else "CMD:0,0\n"
            else:
                det_flag = 1 if detected else 0
                packet = f"$YOLO,{int(linear_pwm)},{int(steer_right_pos)},{det_flag}\n"
            try:
                self.ser.write(packet.encode("ascii"))
            except Exception as e:
                print(f"[SERIAL ERROR] {e}")

        if self.ros_pub is not None:
            twist = Twist()
            if detected:
                twist.linear.x = float(linear_pwm) / 255.0 * 0.35
                twist.angular.z = -float(steer_right_pos) / 115.0 * 1.5
            self.ros_pub.publish(twist)

    def draw_hud(self, frame, bbox, error_x, h_ratio, linear_pwm, steer, fps, detected, tof_blocked):
        h, w = frame.shape[:2]
        cx_screen, cy_screen = w // 2, h // 2

        cv2.line(frame, (cx_screen, 0), (cx_screen, h), (70, 70, 70), 1)
        cv2.line(frame, (0, cy_screen), (w, cy_screen), (70, 70, 70), 1)

        if detected and bbox is not None:
            x1, y1, x2, y2 = [int(v) for v in bbox]
            cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
            box_color = (0, 165, 255) if tof_blocked else (0, 255, 0)
            cv2.rectangle(frame, (x1, y1), (x2, y2), box_color, 2)
            cv2.circle(frame, (cx, cy), 6, (0, 0, 255), -1)
            cv2.line(frame, (cx_screen, cy), (cx, cy), (0, 255, 255), 2)

            bar_len = int(error_x * (w // 4))
            cv2.line(frame, (cx_screen, h - 30), (cx_screen + bar_len, h - 30), box_color, 6)
            cv2.circle(frame, (cx_screen, h - 30), 4, (255, 255, 255), -1)

            label = f"PERSONA | H-Ratio: {h_ratio:.2f}"
            cv2.putText(frame, label, (x1, max(y1 - 10, 20)), cv2.FONT_HERSHEY_SIMPLEX, 0.55, box_color, 2)
        else:
            cv2.putText(frame, "[BUSCANDO PERSONA...]", (max(10, w // 4), cy_screen),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)

        overlay = frame.copy()
        cv2.rectangle(overlay, (10, 10), (355, 140), (0, 0, 0), -1)
        cv2.addWeighted(overlay, 0.65, frame, 0.35, 0, frame)

        cv2.putText(frame, f"FPS: {fps:.1f} | Res: {w}x{h} | ESP: {self.esp_state}", (20, 32),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.48, (0, 255, 255), 1)
        cv2.putText(frame, f"PWM Lin: {linear_pwm}/220 | Steer: {steer:+d}", (20, 56),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.48, (255, 255, 255), 1)

        tof_col = (0, 0, 255) if tof_blocked else (0, 255, 0)
        cv2.putText(frame, f"ToF L/F: {self.dist_left_mm} mm | R/B: {self.dist_right_mm} mm", (20, 80),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.48, tof_col, 1)

        if tof_blocked:
            state_str, state_col = "FRENADO POR ToF (<180mm)", (0, 0, 255)
        elif detected:
            state_str, state_col = "SIGUIENDO PERSONA", (0, 255, 0)
        else:
            state_str, state_col = "DETENIDO (SIN OBJETIVO)", (0, 165, 255)
        cv2.putText(frame, f"Estado: {state_str}", (20, 108), cv2.FONT_HERSHEY_SIMPLEX, 0.5, state_col, 2)
        return frame

    def run(self):
        print("\n[EJECUCION] Bucle de seguimiento activo. Presiona 'q' o ESC para salir.\n")
        prev_time = time.time()
        fps_smooth = 30.0

        try:
            while True:
                if self.ros_node is not None:
                    rclpy.spin_once(self.ros_node, timeout_sec=0.0)
                self.poll_serial_telemetry()

                grabbed, frame = self.cam.read()
                if not grabbed or frame is None:
                    time.sleep(0.01)
                    continue

                curr_time = time.time()
                dt = curr_time - prev_time
                prev_time = curr_time
                fps_smooth = 0.9 * fps_smooth + 0.1 * (1.0 / max(dt, 0.001))
                h, w = frame.shape[:2]

                results = self.model(
                    frame,
                    classes=self.target_classes,
                    conf=self.args.conf,
                    imgsz=self.args.imgsz,
                    verbose=False,
                )[0]

                target_box = None
                max_area = 0.0
                for box in results.boxes:
                    coords = box.xyxy[0].tolist()
                    area = (coords[2] - coords[0]) * (coords[3] - coords[1])
                    if area > max_area:
                        max_area = area
                        target_box = coords

                linear_pwm = 0
                steer_offset = 0
                error_x = 0.0
                h_ratio = 0.0
                tof_blocked = min(self.dist_left_mm, self.dist_right_mm) < self.args.tof_brake_mm
                target_detected = False

                if target_box is not None:
                    self.last_detection_time = curr_time
                    target_detected = True
                    linear_pwm, steer_offset, error_x, h_ratio, tof_blocked = self.controller.compute(
                        target_box, w, h, self.dist_left_mm, self.dist_right_mm, self.args.tof_brake_mm
                    )
                else:
                    if (curr_time - self.last_detection_time) > self.TARGET_TIMEOUT:
                        self.controller.reset()
                        target_detected = False
                        linear_pwm = 0
                        steer_offset = 0

                self.send_command(linear_pwm, steer_offset, target_detected)

                if not self.args.headless:
                    hud_frame = self.draw_hud(
                        frame, target_box, error_x, h_ratio, linear_pwm, steer_offset, fps_smooth, target_detected, tof_blocked
                    )
                    cv2.imshow("Robot Carrito - YOLO Person Tracker + ToF", hud_frame)
                    key = cv2.waitKey(1) & 0xFF
                    if key == ord("q") or key == 27:
                        break

        except KeyboardInterrupt:
            print("\n[INTERRUPCION] Deteniendo por usuario...")
        finally:
            print("[SHUTDOWN] Enviando comando de parada al ESP32...")
            self.send_command(0, 0, detected=False)
            if self.ser and self.ser.is_open:
                self.ser.close()
            self.cam.stop()
            if self.ros_node is not None:
                self.ros_node.destroy_node()
                rclpy.shutdown()
            if not self.args.headless:
                cv2.destroyAllWindows()
            print("[SHUTDOWN] Sistema cerrado limpiamente.")


def main():
    parser = argparse.ArgumentParser(description="Vision YOLO (Personas) + Seguridad ToF para Robot Carrito")
    parser.add_argument("--source", type=str, default="0", help="Camara /dev/video0, indice 0 o URL HTTP/RTSP")
    parser.add_argument("--picam2", action="store_true", help="Usar Picamera2 (CSI-2 en Raspberry Pi)")
    parser.add_argument("--weights", type=str, default="yolo11n.pt", help="Pesos YOLO (.pt, .onnx o carpeta _ncnn_model)")
    parser.add_argument("--width", type=int, default=640, help="Ancho de captura")
    parser.add_argument("--height", type=int, default=480, help="Alto de captura")
    parser.add_argument("--imgsz", type=int, default=320, help="Resolucion de inferencia YOLO")
    parser.add_argument("--conf", type=float, default=0.50, help="Umbral de confianza")
    parser.add_argument("--target-height", type=float, default=0.60, help="Proporcion de altura objetivo")
    parser.add_argument("--kp-steer", type=float, default=135.0, help="Ganancia Proporcional de giro")
    parser.add_argument("--kd-steer", type=float, default=30.0, help="Ganancia Derivativa de giro")
    parser.add_argument("--kp-dist", type=float, default=185.0, help="Ganancia Proporcional de distancia")
    parser.add_argument("--tof-brake-mm", type=int, default=180, help="Umbral ToF de seguridad frontal (mm)")
    parser.add_argument("--port", type=str, default="/dev/ttyUSB0", help="Puerto serie ESP32 (/dev/ttyUSB0, /dev/serial0, COM3)")
    parser.add_argument("--baud", type=int, default=115200, help="Baudios de comunicacion serie")
    parser.add_argument("--protocol", type=str, default="yolo", choices=["yolo", "cmd"],
                        help="Protocolo serie: 'yolo' ($YOLO,lin,steer,det) o 'cmd' (CMD:lin,steer)")
    parser.add_argument("--no-serial", action="store_true", default=False, help="Modo visual sin puerto serie")
    parser.add_argument("--headless", action="store_true", default=False, help="Ejecutar sin ventana OpenCV (ideal SSH/Pi)")
    parser.add_argument("--ros2", action="store_true", default=False, help="Habilitar publicacion ROS 2 /cmd_vel")
    args = parser.parse_args()

    tracker = YoloRobotTracker(args)
    tracker.run()


if __name__ == "__main__":
    main()
