# Proyecto Robótica: Robot Móvil Autónomo con Estabilización Inercial y Evasión Reactiva

Plataforma robótica móvil diferencial (2WD + rueda loca) basada en microcontrolador **ESP32 / ESP32-S3**, sensores Time-of-Flight **VL53L0X**, unidad de medición inercial **MPU6050** y driver MOSFET **TB6612FNG**.

---

## Estructura de Entornos Soportados

```
d:\PROYECTO DE ROBÓTICA\
├── arduino/                 # Entorno Arduino IDE / PlatformIO (C++)
│   ├── robot_autonomo.ino   # Código fuente principal
│   └── platformio.ini       # Configuración para PlatformIO
├── esp_idf/                 # Entorno Oficial Nativo ESP-IDF (C / FreeRTOS)
│   ├── CMakeLists.txt
│   └── main/
│       ├── CMakeLists.txt
│       └── main.c           # Implementación multitarea dual-core
├── micropython/             # Entorno MicroPython (Python 3 para microcontroladores)
│   ├── main.py              # Script principal con bucle de control y FSM
│   ├── mpu6050.py           # Driver MPU6050 con calibración en reposo
│   ├── tb6612.py            # Driver TB6612FNG con active braking
│   └── vl53l0x.py           # Driver VL53L0X con gestión XSHUT
├── micro_ros/               # Entorno micro-ROS para integración con ROS 2 Humble/Iron
│   └── micro_ros_robot.ino  # Nodo ROS 2 con tópicos de sensores y telemetría
├── YOLO/                    # Entorno de Visión e IA en Linux (YOLOv8 / YOLOv11)
│   ├── 01_dataset_collector.py          # Adquisición y auto-etiquetado a ras de piso
│   ├── 02_train_yolo_person.py          # Transfer Learning optimizado para personas
│   ├── 03_optimize_export.py            # Exportación acelerada ONNX / FP16 / NCNN
│   ├── 04_yolo_camera_robot_tracker.py  # Algoritmo de visión en tiempo real y Visual Servoing
│   ├── esp32_firmware_yolo.ino          # Firmware sincronizado ESP32 con parser serie
│   ├── gazebo_ros2_yolo_bridge.py       # Puente para validación en simulación Gazebo
│   ├── requirements.txt                 # Dependencias Python para Linux
│   └── guia_maestra_yolo_linux.md       # Guía paso a paso y defensa técnica
└── docs/                    # Documentación técnica
    └── diagrama_hardware_y_conexion.md # Pinout completo, esquemático y sintonización
```

---

## Resumen de Funcionalidades Implementadas

1. **Heading Hold (Estabilización Rectilínea)**: Controlador Proporcional-Integral (PI) compensando asimetrías de motores TT mediante giróscopo MPU6050 eje Z a 100 Hz.
2. **Evasión Reactiva de Obstáculos**: Detección frontal milimétrica con dos sensores láser ToF VL53L0X. Zona de frenado (<180 mm) y giro pivote sobre su propio eje (±90°) hacia el sector con mayor despeje.
3. **Parada de Emergencia y Retroceso de Seguridad**: Detección crítica (<80 mm), active braking por puente H TB6612FNG, retroceso activo de 250 ms y reorientación.
4. **Telemetría en Tiempo Real**: Diagnóstico continuo a 50 Hz por puerto serie (rumbo, velocidad angular, distancias y estado).
5. **PWM por Hardware a 20 kHz**: Modulación ultrasónica para eliminar ruidos audibles en los motores.
6. **Detección y Seguimiento Visual de Personas (YOLO en Linux + ESP32)**: Arquitectura de subsunción de dos niveles con hilo desacoplado de cámara (cero buffer de latencia), controlador Visual Servoing (PD) para orientación/distancia y prioridad suprema de seguridad reactiva por sensores ToF.
