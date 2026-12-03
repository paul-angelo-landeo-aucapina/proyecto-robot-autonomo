# Núcleo Autónomo de Control, Visión y Localización (`software/core_control/`)

Módulo ejecutable en la **Raspberry Pi Zero 2 W** (y en modo simulación `--sim` en PC) para:

1. **Detección en vivo (NCNN):** Identificación de personas y obstáculos de interior (`person`, `chair`, `couch`, `dining_table`, `backpack`, `suitcase`, `bottle`, etc.) a `256×256` mediante cámara CSI-2 (`Picamera2` / V4L2).
2. **Localización en croquis sin encoders (`localizer.py`):** Fusión de rumbo `MPU6050` (enviado por el ESP32), modelo cinemático `PWM → velocidad` compensado por voltaje 2S y corrección suave contra paredes fijas usando los ToF `VL53L0X` frontal/trasero.
3. **Aprendizaje de obstáculos y replanificación (`floorplan_map.py` + `planner.py`):** Grilla 2D de ocupación que combina paredes fijas del edificio con obstáculos dinámicos descubiertos por ToF/cámara (`learned_obstacles.json`) y replanifica rutas mediante **A\*** suavizado.
4. **Puente WebSocket (`robot_runtime.py`):** Expone el contrato JSON en `ws://<IP>:8765` consumido por la app Android Kotlin definida en [`app/plan_app.md`](../../app/plan_app.md).

## Ejecución rápida

```bash
# Prueba rápida sin hardware (simulación + dry-run)
python3 software/core_control/robot_runtime.py --dry-run

# Servidor WebSocket simulado para probar la app Android Kotlin sin robot físico
python3 software/core_control/robot_runtime.py --sim --ws-port 8765

# Ejecución real en Raspberry Pi Zero 2 W con modelo exportado a NCNN
python3 software/core_control/robot_runtime.py --model yolo11n_ncnn_model --imgsz 256 --port-uart /dev/serial0

# Salón 4x4 m (solo perímetro) + navegación híbrida (A* + política RL NumPy + aprendizaje de sillas/mesas)
python3 software/core_control/robot_runtime.py \
  --map software/core_control/maps/salon_4x4.json \
  --model yolo11n_ncnn_model --imgsz 256 \
  --nav-mode hybrid \
  --nav-policy software/ai_training/policies/nav_dqn_salon.json \
  --port-uart /dev/serial0
```

## Despliegue en Raspberry Pi Zero 2 W

### 1. Qué archivos se transfieren (y cuáles NO)
Solo debés copiar a la Pi Zero 2 W (~30–40 MB en total):
- `software/core_control/` (código runtime y mapas `maps/`).
- La carpeta exportada a NCNN (`model.ncnn.param` y `model.ncnn.bin`) generada con [`03_optimize_export.py`](../ai_training/training/03_optimize_export.py).
- La política RL liviana [`nav_dqn_salon.json`](../ai_training/policies/nav_dqn_salon.json) (`108 KB`, inferencia pura en NumPy).

**No copies** `software/ai_training/training/`, pesos `.pt`, ni `torch` a la Pi. El firmware del DOIT ESP32 (`TARGET_ESP32_DOIT_PIZERO`) se flashea aparte desde la PC por USB con PlatformIO.

### 2. Transferencia automática desde la PC (`rsync` vía SSH)
```bash
chmod +x software/core_control/deploy/deploy_to_rpi.sh
./software/core_control/deploy/deploy_to_rpi.sh pi@raspberrypi.local \
  --model-dir software/core_control/models/yolo11n_ncnn_model
```

### 3. Preparación única dentro de la Raspberry Pi Zero 2 W
El runtime NCNN usa directamente `ncnn`, NumPy y OpenCV: no instala
Ultralytics, Torch ni CUDA. `metadata.yaml`, `model.ncnn.param` y
`model.ncnn.bin` deben permanecer juntos. El ejemplo Python generado por el
exportador no se ejecuta en la Pi.

El modelo incluido tiene entrada fija de **256×256**: mantené `--imgsz 256`.
Se conserva la proporción de imagen con padding y se aplica NMS por clase.
PT/ONNX siguen disponibles en PC si instalaste Ultralytics por separado;
esas dependencias no forman parte de `requirements_rpi.txt`.

[`setup_rpi.sh`](deploy/setup_rpi.sh) habilita el UART `/dev/serial0`, instala `python3-picamera2`, crea swap si falta (evita OOM en `512 MB` RAM), arma `.venv_robot` con `--system-site-packages` (para que `Picamera2` sea visible dentro del venv) e instala `requirements_rpi.txt`:
```bash
ssh pi@raspberrypi.local
chmod +x ~/robot_autonomo/deploy/setup_rpi.sh
~/robot_autonomo/deploy/setup_rpi.sh --install-service
sudo reboot
```

El instalador requiere Raspberry Pi OS de 64 bits e Internet. Las descargas
temporales de pip se guardan en la microSD bajo `~/robot_autonomo/`, no en
`/tmp` (que puede estar en RAM); se eliminan al salir y no se usa caché de pip.
Esto no elimina cachés ni paquetes de una instalación fallida anterior.

Comprobación local sin hardware:
```bash
.venv/bin/python -m unittest discover -s software/core_control/tests -v
```

### 4. Verificación rápida de hardware en la Pi
```bash
# 1) Telemetría UART desde el ESP32 (115200 baudios)
~/robot_autonomo/.venv_robot/bin/python -c "import serial; s=serial.Serial('/dev/serial0',115200,timeout=2); print(s.readline())"

# 2) Arranque manual del servidor WebSocket (ws://<IP_PI>:8765)
~/robot_autonomo/.venv_robot/bin/python ~/robot_autonomo/core_control/robot_runtime.py \
  --map ~/robot_autonomo/core_control/maps/salon_4x4.json \
  --model ~/robot_autonomo/models/yolo11n_ncnn_model --imgsz 256 \
  --nav-mode hybrid --nav-policy ~/robot_autonomo/policies/nav_dqn_salon.json \
  --port-uart /dev/serial0
```
