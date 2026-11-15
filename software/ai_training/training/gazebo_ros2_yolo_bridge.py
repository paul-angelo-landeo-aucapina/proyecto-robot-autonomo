#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
=========================================================================================
MODULO SIMULACION: NODO ROS 2 - PUENTE CAMARA GAZEBO A INFERENCIA YOLO
Proyecto: Robot Movil Autonomo - Deteccion de Personas en Gazebo
=========================================================================================
Funcion:
  - Se suscribe al topico de camara simulada en Gazebo: /camera/image_raw
  - Ejecuta el modelo YOLO (yolov8n / yolov11n) en Linux.
  - Calcula velocidades y publica directamente en /cmd_vel del robot en Gazebo.
  - Permite validar el comportamiento de persecucion/frenado con modelos de personas en simulacion.
=========================================================================================
"""

import sys
import time
import numpy as np
import cv2

try:
    import rclpy
    from rclpy.node import Node
    from sensor_msgs.msg import Image
    from geometry_msgs.msg import Twist
    from cv_bridge import CvBridge
except ImportError:
    print("[ERROR] Este script requiere ROS 2 Humble/Iron y cv_bridge instalados en Linux.")
    sys.exit(1)

from ultralytics import YOLO

class GazeboYoloTrackerNode(Node):
    def __init__(self, weights="yolov8n.pt"):
        super().__init__('gazebo_yolo_tracker_node')
        self.get_logger().info("Iniciando Nodo ROS 2 YOLO Gazebo Tracker...")

        self.model = YOLO(weights)
        self.bridge = CvBridge()

        # Suscriptor a la camara de Gazebo
        self.sub_cam = self.create_subscription(
            Image,
            '/camera/image_raw',
            self.camera_callback,
            10
        )

        # Publicador de velocidad
        self.pub_cmd = self.create_publisher(Twist, '/cmd_vel', 10)

        # Parametros de control Visual Servoing
        self.kp_steer = 1.6
        self.kd_steer = 0.4
        self.kp_dist  = 0.8
        self.target_height_ratio = 0.65
        self.prev_error_x = 0.0
        self.last_time = time.time()
        self.last_det_time = time.time()

    def camera_callback(self, msg):
        try:
            cv_image = self.bridge.imgmsg_to_cv2(msg, desired_encoding='bgr8')
        except Exception as e:
            self.get_logger().error(f"Error convirtiendo imagen: {e}")
            return

        h, w = cv_image.shape[:2]
        now = time.time()
        dt = max(now - self.last_time, 0.001)
        self.last_time = now

        # Inferencia de personas (clase 0)
        results = self.model(cv_image, classes=[0], conf=0.45, imgsz=416, verbose=False)[0]

        target_box = None
        max_area = 0.0
        for box in results.boxes:
            coords = box.xyxy[0].tolist()
            area = (coords[2] - coords[0]) * (coords[3] - coords[1])
            if area > max_area:
                max_area = area
                target_box = coords

        twist = Twist()

        if target_box is not None:
            self.last_det_time = now
            x1, y1, x2, y2 = target_box
            cx = (x1 + x2) / 2.0
            box_h = y2 - y1

            # Control angular
            error_x = (cx - (w / 2.0)) / (w / 2.0)
            deriv_x = (error_x - self.prev_error_x) / dt
            self.prev_error_x = error_x

            angular_z = -(self.kp_steer * error_x + self.kd_steer * deriv_x)
            angular_z = float(np.clip(angular_z, -1.5, 1.5))

            # Control lineal
            h_ratio = box_h / float(h)
            error_dist = self.target_height_ratio - h_ratio
            if error_dist > 0.05:
                align_factor = max(0.0, 1.0 - abs(error_x) * 1.2)
                linear_x = float(np.clip(self.kp_dist * error_dist * align_factor, 0.0, 0.35))
            else:
                linear_x = 0.0

            twist.linear.x = linear_x
            twist.angular.z = angular_z

            # Dibujar en pantalla
            cv2.rectangle(cv_image, (int(x1), int(y1)), (int(x2), int(y2)), (0, 255, 0), 2)
            cv2.putText(cv_image, f"PERSONA DETECTADA | v={linear_x:.2f} m/s", (int(x1), int(y1)-10),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)
        else:
            if (now - self.last_det_time) > 1.0:
                twist.linear.x = 0.0
                twist.angular.z = 0.0
            cv2.putText(cv_image, "BUSCANDO PERSONA...", (20, 40),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)

        self.pub_cmd.publish(twist)
        cv2.imshow("Gazebo Camera - YOLO Person Detector", cv_image)
        cv2.waitKey(1)

def main(args=None):
    rclpy.init(args=args)
    weights = sys.argv[1] if len(sys.argv) > 1 else "yolov8n.pt"
    node = GazeboYoloTrackerNode(weights=weights)
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()
        cv2.destroyAllWindows()

if __name__ == '__main__':
    main()
