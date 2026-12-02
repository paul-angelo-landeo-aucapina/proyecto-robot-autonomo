#!/bin/bash
# Script de configuración de entorno en Raspberry Pi OS (Bookworm)
echo "=== Actualizando sistema e instalando dependencias I2C y Cámara ==="
sudo apt update && sudo apt upgrade -y
sudo apt install -y python3-pip python3-venv python3-opencv python3-picamera2 i2c-tools libopenblas-dev

# Habilitar interfaz I2C automáticamente
sudo raspi-config nonint do_i2c 0

# Crear entorno virtual con acceso a paquetes del sistema (picamera2)
python3 -m venv --system-site-packages venv_sumo
source venv_sumo/bin/activate

pip install --upgrade pip
pip install -r requirements.txt

echo "=== Verificando sensores I2C conectados ==="
i2cdetect -y 1
echo "=== Instalación completada. Activa el entorno con: source venv_sumo/bin/activate ==="
