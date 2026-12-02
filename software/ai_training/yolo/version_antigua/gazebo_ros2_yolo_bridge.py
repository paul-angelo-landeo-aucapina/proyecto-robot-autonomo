#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
=========================================================================================
MODULO SIMULACION: NODO ROS 2 - PUENTE CAMARA GAZEBO + YOLO + EVASION ToF
Proyecto: Robot Movil Autonomo - Deteccion de Personas y Obstaculos en Gazebo
=========================================================================================
Funcion:
  - Se suscribe a la camara simulada (/camera/image_raw) y a los sensores ToF VL53L0X
    simulados en Gazebo (/distance/left y /distance/right, tipo sensor_msgs/msg/Range).
  - Ejecuta YOLO (yolo11n / yolov8n) para detectar personas (clase 'person').
  - Aplica Arquitectura de Subsumption:
      * Capa Suprema ToF: si < 0.08 m -> retroceso de emergencia; si < 0.18 m -> giro pivote
        hacia el lado mas despejado.
      * Capa Vision YOLO: seguimiento Visual Servoing PD cuando el camino esta libre.
=========================================================================================
"""

import sys
import math
import time
import argparse
import numpy as np
import cv2

try:
    import rclpy
    from rclpy.node import Node
    from sensor_msgs.msg import Image, Range
    from geometry_msgs.msg import Twist
    from cv_bridge import CvBridge
except ImportError:
    print("[ERROR] Este script requiere ROS 2 (Humble/Iron/Jazzy) y cv_bridge en Linux.")
    sys.exit(1)

from ultralytics import YOLO


class GazeboYoloTrackerNode(Node):
    def __init__(self, weights="yolo11n.pt", headless=False):
        super().__init__("gazebo_yolo_tracker_node")
        self.get_logger().info("Iniciando Nodo ROS 2 YOLO + ToF Gazebo Tracker...")
        self.headless = headless

        self.model = YOLO(weights, task="detect")
        self.person_cls = self._resolve_person_id()
        self.bridge = CvBridge()

        self.sub_cam = self.create_subscription(Image, "/camera/image_raw", self.camera_callback, 10)
        self.sub_tof_l = self.create_subscription(Range, "/distance/left", self.tof_left_callback, 10)
        self.sub_tof_r = self.create_subscription(Range, "/distance/right", self.tof_right_callback, 10)
        self.pub_cmd = self.create_publisher(Twist, "/cmd_vel", 10)

        self.dist_left_m = 2.0
        self.dist_right_m = 2.0
        self.TOF_CRITICAL_M = 0.08
        self.TOF_BRAKE_M = 0.18
        self.evasion_until = 0.0
        self.evasion_turn_dir = 1.0

        self.kp_steer = 1.6
        self.kd_steer = 0.4
        self.kp_dist = 0.8
        self.target_height_ratio = 0.65
        self.prev_error_x = 0.0
        self.last_time = time.time()
        self.last_det_time = time.time()

    def _resolve_person_id(self):
        names = getattr(self.model, "names", None)
        if isinstance(names, dict):
            for cid, cname in names.items():
                if str(cname).strip().lower() in ("person", "persona"):
                    return [int(cid)]
        return [0]

    def tof_left_callback(self, msg: Range):
        if math.isfinite(msg.range) and msg.range >= msg.min_range:
            self.dist_left_m = min(float(msg.range), 2.0)
        else:
            self.dist_left_m = 2.0

    def tof_right_callback(self, msg: Range):
        if math.isfinite(msg.range) and msg.range >= msg.min_range:
            self.dist_right_m = min(float(msg.range), 2.0)
        else:
            self.dist_right_m = 2.0

    def camera_callback(self, msg: Image):
        try:
            cv_image = self.bridge.imgmsg_to_cv2(msg, desired_encoding="bgr8")
        except Exception as e:
            self.get_logger().error(f"Error convirtiendo imagen: {e}")
            return

        h, w = cv_image.shape[:2]
        now = time.time()
        dt = max(now - self.last_time, 0.005)
        self.last_time = now

        twist = Twist()
        status_label = "BUSCANDO PERSONA"
        status_color = (0, 0, 255)

        # 1. Capa Suprema de Seguridad ToF (Evasion de obstaculos sobre Gazebo)
        min_tof = min(self.dist_left_m, self.dist_right_m)
        if min_tof < self.TOF_CRITICAL_M:
            twist.linear.x = -0.18
            twist.angular.z = 1.0 if self.dist_left_m > self.dist_right_m else -1.0
            self.evasion_until = now + 0.5
            self.evasion_turn_dir = 1.0 if self.dist_left_m > self.dist_right_m else -1.0
            status_label = f"EMERGENCIA ToF ({min_tof*1000:.0f}mm)"
        elif min_tof < self.TOF_BRAKE_M:
            self.evasion_turn_dir = 1.0 if self.dist_left_m > self.dist_right_m else -1.0
            self.evasion_until = now + 0.45
            twist.linear.x = 0.0
            twist.angular.z = 1.2 * self.evasion_turn_dir
            status_label = f"EVASION ToF ({min_tof*1000:.0f}mm)"
            status_color = (0, 165, 255)
        elif now < self.evasion_until:
            twist.linear.x = 0.0
            twist.angular.z = 1.1 * self.evasion_turn_dir
            status_label = "COMPLETANDO GIRO ToF"
            status_color = (0, 165, 255)
        else:
            # 2. Capa de Vision YOLO (deteccion y seguimiento de persona)
            results = self.model(cv_image, classes=self.person_cls, conf=0.45, imgsz=320, verbose=False)[0]
            target_box = None
            max_area = 0.0
            for box in results.boxes:
                coords = box.xyxy[0].tolist()
                area = (coords[2] - coords[0]) * (coords[3] - coords[1])
                if area > max_area:
                    max_area = area
                    target_box = coords

            if target_box is not None:
                self.last_det_time = now
                x1, y1, x2, y2 = target_box
                cx = (x1 + x2) / 2.0
                box_h = max(1.0, y2 - y1)

                error_x = (cx - (w / 2.0)) / (w / 2.0)
                deriv_x = (error_x - self.prev_error_x) / dt
                self.prev_error_x = error_x

                angular_z = -(self.kp_steer * error_x + self.kd_steer * deriv_x)
                angular_z = float(np.clip(angular_z, -1.5, 1.5))

                h_ratio = box_h / float(h)
                error_dist = self.target_height_ratio - h_ratio
                if error_dist > 0.05:
                    align_factor = max(0.0, 1.0 - abs(error_x) * 1.2)
                    linear_x = float(np.clip(self.kp_dist * error_dist * align_factor, 0.0, 0.35))
                else:
                    linear_x = 0.0

                twist.linear.x = linear_x
                twist.angular.z = angular_z
                status_label = f"PERSONA | v={linear_x:.2f} m/s"
                status_color = (0, 255, 0)

                cv2.rectangle(cv_image, (int(x1), int(y1)), (int(x2), int(y2)), (0, 255, 0), 2)
            elif (now - self.last_det_time) > 1.0:
                twist.linear.x = 0.0
                twist.angular.z = 0.0

        self.pub_cmd.publish(twist)

        if not self.headless:
            cv2.putText(cv_image, f"{status_label} | ToF L:{self.dist_left_m:.2f}m R:{self.dist_right_m:.2f}m",
                        (15, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.55, status_color, 2)
            cv2.imshow("Gazebo Camera - YOLO + ToF", cv_image)
            cv2.waitKey(1)


def main(args=None):
    parser = argparse.ArgumentParser(description="Puente Gazebo ROS 2 Camara YOLO + ToF")
    parser.add_argument("--weights", type=str, default="yolo11n.pt", help="Pesos YOLO (.pt/.onnx)")
    parser.add_argument("--headless", action="store_true", help="Sin ventana OpenCV (Docker/SSH)")
    parsed, ros_args = parser.parse_known_args()

    rclpy.init(args=ros_args)
    node = GazeboYoloTrackerNode(weights=parsed.weights, headless=parsed.headless)
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.pub_cmd.publish(Twist())
        node.destroy_node()
        rclpy.shutdown()
        if not parsed.headless:
            cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
