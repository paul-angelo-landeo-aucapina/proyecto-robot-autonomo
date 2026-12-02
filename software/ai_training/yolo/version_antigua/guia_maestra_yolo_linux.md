# Guía Maestra de Cámara, YOLO (Personas) y Seguridad ToF en el Robot Autónomo

## 1. Arquitectura de Subsunción en 2 Niveles (Cámara YOLO + Sensores ToF)

```text
+-------------------------------------------------------------------------------+
|              NIVEL SUPERIOR: VISIÓN IA (PC LINUX / RPI ZERO 2 W)              |
|                                                                               |
|  [Cámara USB / CSI-2 Picamera2 / IP] -> [Hilo Desacoplado Zero-Buffer]        |
|                                                  |                            |
|                                                  v                            |
|                                        [Inferencia YOLO11n / NCNN]            |
|                                         (Detección clase 'person')            |
|                                                  |                            |
|                                                  v                            |
|                             [Visual Servoing PD + Compensación Zona Muerta]   |
|                             (Lee telemetría ToF para frenar ante obstáculos)  |
+--------------------------------------------------+----------------------------+
                                                   | Serial / UART2 (115200 bps)
                                                   | $YOLO,<lin>,<steer>,<det>
                                                   | o CMD:<lin>,<steer>
                                                   v
+-------------------------------------------------------------------------------+
|              NIVEL INFERIOR: CONTROL EN TIEMPO REAL (ESP32 / S3)              |
|                                                                               |
|  [MPU6050 Gyro Z @ 100 Hz] ---> Heading Hold PI y giros de precisión ±90°     |
|                                                                               |
|  [2x ToF VL53L0X (XSHUT)] ----> CAPA SUPREMA DE SEGURIDAD (OBSTÁCULOS)        |
|                                  - < 180 mm: Frenado activo y giro pivote     |
|                                  - < 80 mm:  Frenado crítico y retroceso 250ms|
|                                                                               |
|  [Driver TB6612FNG] ----------> PWM Hardware @ 20 kHz a Motores TT            |
+-------------------------------------------------------------------------------+
```

---

## 2. Mapa de Entornos y Archivos del Proyecto (`D:\PROYECTO DE ROBÓTICA`)

| Entorno | Archivos Clave | Función |
| :--- | :--- | :--- |
| **Python PC / RPi (`YOLO/`)** | `01_dataset_collector.py`<br>`02_train_yolo_person.py`<br>`03_optimize_export.py`<br>`04_yolo_camera_robot_tracker.py`<br>`rpi_zero2w_vision_node.py`<br>`gazebo_ros2_yolo_bridge.py` | Recolección auto-etiquetada, entrenamiento YOLO11n/v8n, exportación NCNN/ONNX, seguimiento de personas en tiempo real con fusión de telemetría ToF y puente Gazebo ROS 2 con evasión ToF. |
| **Arduino / PlatformIO (`arduino/`)** | `robot_autonomo_yolo.ino`<br>`robot_autonomo.ino`<br>`robot_point_to_point.ino` | Firmware ESP32/ESP32-S3 con lectura **no bloqueante** de `2x VL53L0X`, IMU `MPU6050`, puente H `TB6612FNG` y parser `$YOLO` + `CMD:` con prioridad absoluta ToF. |
| **ESP-IDF Nativo (`esp_idf/main/`)** | `vl53l0x_driver.h`<br>`main.c`<br>`main_p2p.c` | Driver real I2C `VL53L0X` en C, tareas Dual-Core FreeRTOS, recepción UART0 `$YOLO` / `CMD:` y evasión ToF. |
| **MicroPython (`micropython/`)** | `vl53l0x.py`<br>`main.py`<br>`point_to_point.py`<br>`mpu6050.py`, `tb6612.py` | Driver `VL53L0X` completo en MicroPython (calibración + modo continuo no bloqueante), bucle principal con lectura serial no bloqueante `uselect` para YOLO y prioridad ToF. |
| **micro-ROS (`micro_ros/`)** | `micro_ros_robot.ino` | Nodo ROS 2 embebido: publica `/distance/left`, `/distance/right`, `/imu/data_raw`, `/robot/telemetry` y suscribe a `/cmd_vel` con anulación de seguridad ToF. |

---

## 3. Comandos Rápidos de Uso (YOLO + Cámara + ToF)

```bash
# 1. Instalar dependencias (sin generar archivos .pyc: usar python3 -B)
pip install -r requirements.txt

# 2. Recolectar dataset desde cámara rasante del robot
python3 -B 01_dataset_collector.py --source 0 --preset person --output-dir ./dataset_personas

# 3. Entrenar YOLO11n para personas (o multi-clase con --preset indoor)
python3 -B 02_train_yolo_person.py --data ./dataset_personas/data.yaml --epochs 40 --imgsz 320

# 4. Exportar a NCNN (Raspberry Pi Zero 2 W) u ONNX (PC Linux/Windows)
python3 -B 03_optimize_export.py --weights ./entrenamiento_yolo_robot/detector_personas_robot/weights/best.pt --format ncnn --imgsz 256

# 5a. Tracker PC Linux/Windows conectado por USB al ESP32 (robot_autonomo_yolo.ino)
python3 -B 04_yolo_camera_robot_tracker.py --source 0 --weights yolo11n.pt --port /dev/ttyUSB0 --protocol yolo

# 5b. Nodo embebido en Raspberry Pi Zero 2 W (CSI-2 Picamera2 + NCNN + UART2)
python3 -B rpi_zero2w_vision_node.py --model yolo11n_ncnn_model --imgsz 256 --port /dev/serial0

# 5c. Validación en Gazebo ROS 2 (Cámara + ToF /distance/left y /distance/right)
python3 -B gazebo_ros2_yolo_bridge.py --weights yolo11n.pt
```
