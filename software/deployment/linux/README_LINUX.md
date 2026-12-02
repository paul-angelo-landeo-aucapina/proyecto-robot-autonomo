# Entorno Linux (`linux/`) — Cámara + YOLO (Personas) + Sensores ToF (`VL53L0X`)

Este directorio centraliza las herramientas nativas para operar el robot autónomo en **Linux (Ubuntu 22.04/24.04, Debian, Raspberry Pi OS 64-bit o WSL2)**.

---

## 1. Archivos del entorno Linux (`linux/` + `YOLO/`)

| Archivo | Propósito |
| :--- | :--- |
| `setup_linux_robot.sh` | Configura grupos `dialout/video/i2c`, reglas `udev` (`/dev/esp32_robot`), entorno virtual `.venv_linux` e instala `YOLO/requirements.txt` + `smbus2`. |
| `run_yolo_linux.sh` | Lanza el tracker en PC Linux (`bash run_yolo_linux.sh pc`) o en Raspberry Pi Zero 2 W (`bash run_yolo_linux.sh rpi`) autodetectando el puerto serial. |
| `run_gazebo_yolo_linux.sh` | Lanza el puente ROS 2 (`/camera/image_raw` + `/distance/left` + `/distance/right` -> `/cmd_vel`) en Gazebo. |
| `vl53l0x_linux_i2c.py` | Driver nativo `VL53L0X` sobre `/dev/i2c-1` (`smbus2` + `XSHUT`) para leer sensores ToF directamente desde una SBC Linux sin depender del ESP32. |
| `tof_obstacle_monitor_linux.py` | Monitor CLI en Linux para validar obstáculos ToF (`LIBRE`, `<180mm OBSTACULO`, `<80mm CRITICO`) tanto por `--mode serial` (ESP32) como por `--mode i2c` (`/dev/i2c-1`). |
| `99-esp32-robot.rules` | Reglas `udev` para crear `/dev/esp32_robot` en CP210x, CH340 y ESP32-S3 nativo. |
| `robot-yolo-tof.service` | Servicio `systemd` para arranque automático en Raspberry Pi. |

---

## 2. Inicio Rápido en Linux

```bash
# 1. Preparar entorno Linux (una sola vez)
cd linux
chmod +x setup_linux_robot.sh run_yolo_linux.sh run_gazebo_yolo_linux.sh
./setup_linux_robot.sh

# 2. Probar detección de obstáculos ToF desde Linux (vía ESP32 serial o directo por I2C)
python3 -B tof_obstacle_monitor_linux.py --mode serial --port /dev/ttyUSB0
# O conectado directo a Raspberry Pi / Jetson (/dev/i2c-1):
python3 -B tof_obstacle_monitor_linux.py --mode i2c --i2c-bus 1 --xshut-left 17 --xshut-right 27

# 3. Ejecutar cámara + YOLO (personas) + seguridad ToF
./run_yolo_linux.sh pc     # PC / Laptop Linux con cámara USB (/dev/video0)
./run_yolo_linux.sh rpi    # Raspberry Pi Zero 2 W con cámara CSI-2 + NCNN

# 4. Ejecutar en Gazebo ROS 2 (cámara + ToF simulados)
./run_gazebo_yolo_linux.sh
```
