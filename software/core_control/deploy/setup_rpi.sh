#!/usr/bin/env bash
# Provision a Raspberry Pi Zero 2 W (Raspberry Pi OS 64-bit) for robot_runtime.py.
set -euo pipefail

APP_DIR="${APP_DIR:-$HOME/robot_autonomo}"
VENV_DIR="$APP_DIR/.venv_robot"
INSTALL_SERVICE=false

for arg in "$@"; do
  case "$arg" in
    --install-service) INSTALL_SERVICE=true ;;
    --help|-h)
      echo "Usage: $0 [--install-service]"
      exit 0
      ;;
    *)
      echo "[ERROR] Unknown option: $arg" >&2
      exit 1
      ;;
  esac
done

echo "[1/5] Installing system packages (Picamera2, Python venv, OpenBLAS, rsync)..."
sudo apt-get update
sudo apt-get install -y python3-venv python3-pip python3-picamera2 libopenblas0 rsync

echo "[2/5] Configuring UART (/dev/serial0) and hardware groups..."
if command -v raspi-config >/dev/null 2>&1; then
  # Enable UART hardware (0 = enable) and disable serial login console (1 = disable)
  sudo raspi-config nonint do_serial_hw 0
  sudo raspi-config nonint do_serial_cons 1
else
  echo "[WARN] raspi-config not found; verify enable_uart=1 in /boot/firmware/config.txt manually."
fi
sudo usermod -aG dialout,video "$USER"

echo "[3/5] Ensuring >= 1024 MB swap to prevent OOM on 512 MB RAM..."
SWAP_MB="$(free -m | awk '/^Swap:/ {print $2}')"
if [ "${SWAP_MB:-0}" -lt 512 ]; then
  if [ ! -f /swapfile ]; then
    sudo fallocate -l 1G /swapfile || sudo dd if=/dev/zero of=/swapfile bs=1M count=1024
    sudo chmod 600 /swapfile
    sudo mkswap /swapfile
  fi
  sudo swapon /swapfile || true
  if ! grep -q '^/swapfile ' /etc/fstab; then
    echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
  fi
fi

echo "[4/5] Creating Python virtualenv with --system-site-packages (exposes apt Picamera2)..."
mkdir -p "$APP_DIR"
# Pi OS may mount /tmp as a small RAM-backed filesystem. Keep pip's
# temporary wheels on the microSD instead, including for its own upgrade.
export TMPDIR
TMPDIR="$(mktemp -d "$APP_DIR/.pip-tmp.XXXXXX")"
trap 'rm -rf -- "$TMPDIR"' EXIT
export PIP_NO_CACHE_DIR=1
python3 -m venv --system-site-packages "$VENV_DIR"
"$VENV_DIR/bin/pip" install --upgrade pip
"$VENV_DIR/bin/pip" install -r "$APP_DIR/core_control/requirements_rpi.txt"

echo "[5/5] Verifying Python imports..."
"$VENV_DIR/bin/python" -c "import numpy, serial, websockets, cv2, ncnn; print('[OK] Core RPi dependencies ready')"
"$VENV_DIR/bin/python" -c "from picamera2 import Picamera2; print('[OK] Picamera2 accessible inside venv')" || \
  echo "[WARN] Picamera2 import failed; check CSI-2 camera connection and reboot."

if [ "$INSTALL_SERVICE" = true ]; then
  SERVICE_SRC="$APP_DIR/deploy/robot-runtime.service"
  if [ ! -f "$SERVICE_SRC" ]; then
    echo "[ERROR] Missing systemd template: $SERVICE_SRC" >&2
    exit 1
  fi
  sed -e "s|__USER__|$USER|g" -e "s|__APP_DIR__|$APP_DIR|g" "$SERVICE_SRC" | \
    sudo tee /etc/systemd/system/robot-runtime.service >/dev/null
  sudo systemctl daemon-reload
  sudo systemctl enable robot-runtime.service
  echo "[OK] Installed and enabled robot-runtime.service"
fi

echo "[DONE] Reboot recommended if UART or groups were updated: sudo reboot"
