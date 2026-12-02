#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
YOLO_DIR="${ROOT_DIR}/YOLO"
VENV_DIR="${ROOT_DIR}/.venv_linux"

# Cargar ROS 2 instalado en Linux (Jazzy, Iron o Humble)
for distro in jazzy iron humble; do
    if [ -f "/opt/ros/${distro}/setup.bash" ]; then
        # shellcheck disable=SC1090
        source "/opt/ros/${distro}/setup.bash"
        echo "[ROS 2] Entorno cargado: ${distro}"
        break
    fi
done

if [ -f "${VENV_DIR}/bin/activate" ]; then
    # shellcheck disable=SC1091
    source "${VENV_DIR}/bin/activate"
fi

cd "${YOLO_DIR}"
exec python3 -B gazebo_ros2_yolo_bridge.py --weights yolo11n.pt "$@"
