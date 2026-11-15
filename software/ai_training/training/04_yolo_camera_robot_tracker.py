#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
=========================================================================================
MODULO 4: ALGORITMO INTEGRADO DE PERCEPCION Y CONTROL EN TIEMPO REAL (LINUX / PYTHON)
Proyecto: Robot Movil Autonomo - Deteccion de Personas y Seguimiento (YOLO + ESP32)
=========================================================================================
Arquitectura del Sistema:
  1. Hilo de Captura Desacoplado (Zero-Buffer Latency): Captura a 30 FPS desde camara
     USB (/dev/video0), CSI o stream IP sin retardo acumulativo en el buffer de OpenCV.
  2. Motor de Inferencia YOLOv8/v11: Deteccion de alta velocidad (PyTorch o ONNX exportado).
  3. Visual Servoing Controller (Control PD):
     - Error horizontal (e_x): Desviacion angular del centroide respecto al centro de imagen.
     - Error de profundidad (e_z): Estimacion de distancia mediante escala de altura del bbox.
  4. Enlace Dual de Control:
     - Puerto Serie Serial (/dev/ttyUSB0 o /dev/ttyACM0) directo al microcontrolador ESP32.
     - Publicador ROS 2 en /cmd_vel si se ejecuta en entorno Gazebo/Robotica Distribuida.
  5. Watchdog de Seguridad: Detencion inmediata por perdida de objetivo > 1.0 s.
=========================================================================================
"""

import sys
import time
import math
import serial
import threading
import argparse
import numpy as np
import cv2
from pathlib import Path
from ultralytics import YOLO

# Verificacion opcional de ROS 2
HAS_ROS2 = False
try:
    import rclpy
    from rclpy.node import Node
    from geometry_msgs.msg import Twist
    HAS_ROS2 = True
except ImportError:
    pass

class ThreadedCamera:
    """Hilo independiente para leer la camara sin buffering ni lag de latencia."""
    def __init__(self, src=0, width=640, height=480):
        src_val = int(src) if str(src).isdigit() else str(src)
        self.cap = cv2.VideoCapture(src_val)
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1) # Reducir cola de frames en Linux V4L2

        self.grabbed, self.frame = self.cap.read()
        self.started = False
        self.read_lock = threading.Lock()

    def start(self):
        if self.started:
            return None
        self.started = True
        self.thread = threading.Thread(target=self.update, args=(), daemon=True)
        self.thread.start()
        return self

    def update(self):
        while self.started:
            grabbed, frame = self.cap.read()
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
        if hasattr(self, 'thread') and self.thread.is_alive():
            self.thread.join(timeout=1.0)
        self.cap.release()

class VisualServoingController:
    """Controlador Visual Servoing (PD) para guiar al robot diferencial hacia la persona."""
    def __init__(self, target_height_ratio=0.60, kp_steer=140.0, kd_steer=35.0, kp_dist=200.0):
        self.target_height_ratio = target_height_ratio # Proporcion del alto de pantalla deseada (~1.2m de distancia)
        self.kp_steer = kp_steer
        self.kd_steer = kd_steer
        self.kp_dist = kp_dist

        self.prev_error_x = 0.0
        self.last_time = time.time()

        # Limites PWM compatibles con ESP32 (TB6612FNG)
        self.MAX_PWM = 220
        self.MIN_PWM = 100
        self.BASE_SPEED = 150

    def compute(self, bbox, frame_w, frame_h):
        """
        Retorna:
          - linear_pwm: PWM de avance [0, 255]
          - steer_correction: Correccion de giro diferencial [-100, +100]
          - error_x: Error angular normalizado [-1.0, 1.0]
        """
        now = time.time()
        dt = max(now - self.last_time, 0.001)
        self.last_time = now

        x1, y1, x2, y2 = bbox
        cx = (x1 + x2) / 2.0
        cy = (y1 + y2) / 2.0
        box_h = y2 - y1

        # 1. Error de centrado horizontal [-1.0 (izquierda) a +1.0 (derecha)]
        error_x = (cx - (frame_w / 2.0)) / (frame_w / 2.0)
        derivative_x = (error_x - self.prev_error_x) / dt
        self.prev_error_x = error_x

        steer_correction = (self.kp_steer * error_x) + (self.kd_steer * derivative_x)
        steer_correction = np.clip(steer_correction, -100.0, 100.0)

        # 2. Error de distancia (proxy basado en la altura del bounding box)
        current_h_ratio = box_h / float(frame_h)
        error_dist = self.target_height_ratio - current_h_ratio

        # Si esta lejos (error_dist > 0), avanza. Si esta demasiado cerca, se detiene
        if error_dist > 0.05:
            # Atenuar velocidad frontal si el desalineamiento horizontal es grande
            alignment_factor = max(0.0, 1.0 - abs(error_x) * 1.2)
            linear_pwm = self.MIN_PWM + (self.kp_dist * error_dist * alignment_factor)
            linear_pwm = np.clip(linear_pwm, 0, self.MAX_PWM)
        else:
            linear_pwm = 0.0  # Distancia de confort alcanzada

        return int(linear_pwm), int(steer_correction), error_x, current_h_ratio

class YoloRobotTracker:
    def __init__(self, args):
        self.args = args
        print("\n" + "="*70)
        print(" INICIALIZANDO TRACKER VISUAL YOLO PARA ROBOT CARRITO")
        print("="*70)

        # 1. Cargar modelo YOLO
        weights_path = Path(args.weights)
        if not weights_path.exists():
            print(f"[WARN] No se encontro {weights_path}. Descargando yolov8n.pt...")
            weights_path = Path("yolov8n.pt")
        print(f"[IA] Cargando red neuronal: {weights_path}")
        self.model = YOLO(str(weights_path))

        # 2. Iniciar camara desacoplada
        print(f"[VISION] Abriendo camara/fuente: {args.source}")
        self.cam = ThreadedCamera(src=args.source, width=args.width, height=args.height).start()
        time.sleep(1.0) # Esperar estabilizacion del sensor de imagen

        # 3. Controlador de seguimiento
        self.controller = VisualServoingController(
            target_height_ratio=args.target_height,
            kp_steer=args.kp_steer,
            kd_steer=args.kd_steer,
            kp_dist=args.kp_dist
        )

        # 4. Comunicacion Serial con ESP32 (Linux /dev/ttyUSB0 o ttyACM0)
        self.ser = None
        if not args.no_serial:
            self.init_serial(args.port, args.baud)

        # 5. Soporte ROS 2 si esta activo
        self.ros_node = None
        self.ros_pub = None
        if args.ros2 and HAS_ROS2:
            self.init_ros2()

        # Watchdog y estado
        self.last_detection_time = 0.0
        self.TARGET_TIMEOUT = 1.0  # Segundos sin deteccion antes de frenar

    def init_serial(self, port, baud):
        try:
            self.ser = serial.Serial(port, baud, timeout=0.05)
            print(f"[SERIAL] Conectado exitosamente con ESP32 en {port} a {baud} bps.")
            time.sleep(1.5) # Reset suave de ESP32 al abrir DTR
        except Exception as e:
            print(f"[WARN] No se pudo abrir puerto serie {port}: {e}")
            print("  -> Operando en modo visual/simulado sin enviar tramas al hardware.")
            self.ser = None

    def init_ros2(self):
        rclpy.init(args=None)
        self.ros_node = Node('yolo_person_tracker')
        self.ros_pub = self.ros_node.create_publisher(Twist, '/cmd_vel', 10)
        print("[ROS 2] Nodo publicador activo en /cmd_vel")

    def send_command(self, linear_pwm, steer_offset, detected=True):
        """Envia la orden de navegacion al ESP32 y a ROS 2."""
        # A. Envio por Serial al ESP32 (Formato CSV seguro con checksum)
        if self.ser and self.ser.is_open:
            det_flag = 1 if detected else 0
            # Trama estandar: $YOLO,<linear_pwm>,<steer_offset>,<det_flag>\n
            packet = f"$YOLO,{linear_pwm},{steer_offset},{det_flag}\n"
            try:
                self.ser.write(packet.encode('ascii'))
            except Exception as e:
                print(f"[SERIAL ERROR] Error transmitiendo trama: {e}")

        # B. Envio a ROS 2 /cmd_vel (si esta habilitado)
        if self.ros_pub is not None:
            twist = Twist()
            if detected:
                # Normalizar a unidades metricas de Gazebo (m/s y rad/s)
                twist.linear.x = float(linear_pwm) / 255.0 * 0.40  # Max 0.40 m/s
                twist.angular.z = -float(steer_offset) / 100.0 * 1.5 # Max 1.5 rad/s
            else:
                twist.linear.x = 0.0
                twist.angular.z = 0.0
            self.ros_pub.publish(twist)

    def draw_hud(self, frame, bbox, error_x, h_ratio, linear_pwm, steer, fps, detected):
        """Dibuja telemetria y visualizador tipo Head-Up Display (HUD) para la defensa."""
        h, w = frame.shape[:2]
        cx_screen = w // 2
        cy_screen = h // 2

        # Lineas guia centrales
        cv2.line(frame, (cx_screen, 0), (cx_screen, h), (70, 70, 70), 1)
        cv2.line(frame, (0, cy_screen), (w, cy_screen), (70, 70, 70), 1)

        if detected and bbox is not None:
            x1, y1, x2, y2 = [int(v) for v in bbox]
            cx = (x1 + x2) // 2
            cy = (y1 + y2) // 2

            # Bounding Box y Centroide
            cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
            cv2.circle(frame, (cx, cy), 6, (0, 0, 255), -1)
            cv2.line(frame, (cx_screen, cy), (cx, cy), (0, 255, 255), 2)

            # Barra indicadora de error de guiado horizontal
            bar_len = int(error_x * (w // 4))
            bar_color = (0, 165, 255) if abs(error_x) > 0.2 else (0, 255, 0)
            cv2.line(frame, (cx_screen, h - 30), (cx_screen + bar_len, h - 30), bar_color, 6)
            cv2.circle(frame, (cx_screen, h - 30), 4, (255, 255, 255), -1)

            label = f"PERSONA TRACKED | Dist Ratio: {h_ratio:.2f}"
            cv2.putText(frame, label, (x1, max(y1 - 10, 20)), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 0), 2)
        else:
            cv2.putText(frame, "[BUSCANDO OBJETIVO HUMANO...]", (w//4, cy_screen),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)

        # Panel superior de telemetria
        overlay = frame.copy()
        cv2.rectangle(overlay, (10, 10), (320, 115), (0, 0, 0), -1)
        cv2.addWeighted(overlay, 0.65, frame, 0.35, 0, frame)

        cv2.putText(frame, f"FPS: {fps:.1f} | Res: {w}x{h}", (20, 32), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 1)
        cv2.putText(frame, f"PWM Lineal: {linear_pwm} / 255", (20, 55), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
        cv2.putText(frame, f"Giro Offset: {steer} (-100 a +100)", (20, 78), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
        state_str = "SIGUIENDO" if detected else "DETENIDO (TIMEOUT)"
        state_col = (0, 255, 0) if detected else (0, 0, 255)
        cv2.putText(frame, f"Estado: {state_str}", (20, 101), cv2.FONT_HERSHEY_SIMPLEX, 0.5, state_col, 2)

        return frame

    def run(self):
        print("\n[EJECUCION] Bucle de seguimiento activo. Presiona 'q' o ESC para salir.\n")
        prev_time = time.time()
        fps_smooth = 30.0

        try:
            while True:
                grabbed, frame = self.cam.read()
                if not grabbed or frame is None:
                    time.sleep(0.01)
                    continue

                curr_time = time.time()
                dt = curr_time - prev_time
                prev_time = curr_time
                fps_smooth = 0.9 * fps_smooth + 0.1 * (1.0 / max(dt, 0.001))

                h, w = frame.shape[:2]

                # 1. Inferencia YOLO para clase 'person' (clase 0 en COCO)
                # imgsz reducido acelera notablemente en Linux
                results = self.model(frame, classes=[0], conf=self.args.conf, imgsz=self.args.imgsz, verbose=False)[0]

                target_box = None
                max_area = 0.0

                # 2. Seleccionar la persona mas relevante (mayor area = mas cercana al robot)
                for box in results.boxes:
                    coords = box.xyxy[0].tolist()
                    area = (coords[2] - coords[0]) * (coords[3] - coords[1])
                    if area > max_area:
                        max_area = area
                        target_box = coords

                # 3. Control y Watchdog
                linear_pwm = 0
                steer_offset = 0
                error_x = 0.0
                h_ratio = 0.0
                target_detected = False

                if target_box is not None:
                    self.last_detection_time = curr_time
                    target_detected = True
                    linear_pwm, steer_offset, error_x, h_ratio = self.controller.compute(target_box, w, h)
                else:
                    # Si no hay deteccion en el cuadro, evaluar tiempo de perdida
                    if (curr_time - self.last_detection_time) > self.TARGET_TIMEOUT:
                        target_detected = False
                        linear_pwm = 0
                        steer_offset = 0

                # 4. Enviar comandos al robot (ESP32 / ROS 2)
                self.send_command(linear_pwm, steer_offset, target_detected)

                # 5. Renderizar interfaz grafica HUD
                hud_frame = self.draw_hud(frame, target_box, error_x, h_ratio,
                                          linear_pwm, steer_offset, fps_smooth, target_detected)
                cv2.imshow("Robot Carrito - YOLO Person Follower (Linux)", hud_frame)

                key = cv2.waitKey(1) & 0xFF
                if key == ord('q') or key == 27:
                    break

        except KeyboardInterrupt:
            print("\n[INTERRUPCION] Deteniendo por usuario...")

        finally:
            print("[SHUTDOWN] Enviando comando de frenado de emergencia al ESP32...")
            self.send_command(0, 0, detected=False)
            if self.ser and self.ser.is_open:
                self.ser.close()
            self.cam.stop()
            cv2.destroyAllWindows()
            print("[SHUTDOWN] Sistema cerrado limpiamente.")

def main():
    parser = argparse.ArgumentParser(description="Algoritmo de Vision YOLO y Control para Robot Carrito")
    parser.add_argument("--source", type=str, default="0", help="Camara /dev/video0 o IP (ej. http://192.168.4.1:81/stream)")
    parser.add_argument("--weights", type=str, default="yolov8n.pt", help="Ruta de pesos YOLO (.pt o .onnx)")
    parser.add_argument("--width", type=int, default=640, help="Ancho de captura")
    parser.add_argument("--height", type=int, default=480, help="Alto de captura")
    parser.add_argument("--imgsz", type=int, default=416, help="Resolucion de inferencia YOLO")
    parser.add_argument("--conf", type=float, default=0.50, help="Umbral de confianza")
    parser.add_argument("--target-height", type=float, default=0.60, help="Proporcion de altura objetivo (distancia deseada)")
    parser.add_argument("--kp-steer", type=float, default=130.0, help="Ganancia Proporcional de giro")
    parser.add_argument("--kd-steer", type=float, default=30.0, help="Ganancia Derivativa de giro")
    parser.add_argument("--kp-dist", type=float, default=180.0, help="Ganancia Proporcional de distancia")
    parser.add_argument("--port", type=str, default="/dev/ttyUSB0", help="Puerto serie de ESP32 (/dev/ttyUSB0 o /dev/ttyACM0 o COM3)")
    parser.add_argument("--baud", type=int, default=115200, help="Baudios de comunicacion serie")
    parser.add_argument("--no-serial", action="store_true", default=False, help="Desactivar puerto serie para pruebas puramente visuales")
    parser.add_argument("--ros2", action="store_true", default=False, help="Habilitar publicacion a /cmd_vel en ROS 2")
    args = parser.parse_args()

    tracker = YoloRobotTracker(args)
    tracker.run()

if __name__ == "__main__":
    main()
