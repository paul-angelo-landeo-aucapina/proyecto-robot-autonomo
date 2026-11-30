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
```
