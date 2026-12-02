#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
YOLO_DIR="${ROOT_DIR}/YOLO"
VENV_DIR="${ROOT_DIR}/.venv_linux"

echo "=================================================================="
echo " CONFIGURACION DE ENTORNO LINUX (CAMARA + YOLO + ToF + ESP32)"
echo "=================================================================="

# 1. Permisos de hardware en Linux (Serial, Camara V4L2, Bus I2C)
for grp in dialout video i2c gpio; do
    if getent group "$grp" >/dev/null 2>&1; then
        sudo usermod -aG "$grp" "$USER" || true
    fi
done
echo "[OK] Permisos de grupos agregados para usuario: $USER"

# 2. Reglas udev para alias estable /dev/esp32_robot
if [ -f "${SCRIPT_DIR}/99-esp32-robot.rules" ]; then
    sudo cp "${SCRIPT_DIR}/99-esp32-robot.rules" /etc/udev/rules.d/99-esp32-robot.rules
    sudo udevadm control --reload-rules
    sudo udevadm trigger
    echo "[OK] Reglas udev instaladas en /etc/udev/rules.d/99-esp32-robot.rules"
fi

# 3. Entorno virtual Python (con --system-site-packages para ver Picamera2 en RPi OS)
if [ ! -d "${VENV_DIR}" ]; then
    python3 -m venv --system-site-packages "${VENV_DIR}"
fi
# shellcheck disable=SC1091
source "${VENV_DIR}/bin/activate"
python3 -m pip install --upgrade pip
python3 -m pip install -r "${YOLO_DIR}/requirements.txt"
python3 -m pip install smbus2

# 4. Diagnostico de dispositivos Linux
echo ""
echo "--- Dispositivos detectados en Linux ---"
ls -l /dev/video* 2>/dev/null || echo "  [INFO] Sin camaras V4L2 (/dev/video*) conectadas ahora."
ls -l /dev/ttyUSB* /dev/ttyACM* /dev/serial0 /dev/esp32_robot 2>/dev/null || echo "  [INFO] Sin puertos seriales ESP32 conectados ahora."
ls -l /dev/i2c-* 2>/dev/null || echo "  [INFO] Sin buses I2C (/dev/i2c-*) habilitados."

echo ""
echo "[LISTO] Para activar el entorno en Linux ejecuta:"
echo "  source ${VENV_DIR}/bin/activate"
echo "  bash ${SCRIPT_DIR}/run_yolo_linux.sh"
echo "=================================================================="
