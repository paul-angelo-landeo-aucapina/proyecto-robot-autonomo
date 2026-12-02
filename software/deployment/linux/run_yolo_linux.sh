#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
YOLO_DIR="${ROOT_DIR}/YOLO"
VENV_DIR="${ROOT_DIR}/.venv_linux"

if [ -f "${VENV_DIR}/bin/activate" ]; then
    # shellcheck disable=SC1091
    source "${VENV_DIR}/bin/activate"
fi

# Auto-deteccion del puerto serial del ESP32 en Linux
PORT=""
for cand in /dev/esp32_robot /dev/ttyUSB0 /dev/ttyACM0 /dev/serial0; do
    if [ -e "$cand" ]; then
        PORT="$cand"
        break
    fi
done

MODE="${1:-pc}" # "pc" (USB/webcam) o "rpi" (Pi Zero 2 W CSI-2 + NCNN)

cd "${YOLO_DIR}"
if [ "$MODE" = "rpi" ]; then
    SERIAL_ARG="${PORT:-/dev/serial0}"
    echo "[LINUX] Lanzando nodo embebido RPi Zero 2 W (CSI-2 + NCNN + ToF) en ${SERIAL_ARG}..."
    exec python3 -B rpi_zero2w_vision_node.py \
        --model yolo11n_ncnn_model \
        --imgsz 256 \
        --port "${SERIAL_ARG}"
else
    if [ -n "${PORT}" ]; then
        echo "[LINUX] Lanzando tracker YOLO + ToF conectado a ${PORT}..."
        exec python3 -B 04_yolo_camera_robot_tracker.py \
            --source 0 \
            --weights yolo11n.pt \
            --imgsz 320 \
            --port "${PORT}" \
            --protocol yolo
    else
        echo "[LINUX] No se detecto ESP32 por USB; iniciando en modo visual (--no-serial)..."
        exec python3 -B 04_yolo_camera_robot_tracker.py \
            --source 0 \
            --weights yolo11n.pt \
            --imgsz 320 \
            --no-serial
    fi
fi
