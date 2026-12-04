# TinyML en ESP32-S3 — Evasión ToF + Seguimiento de Ruta desde Teléfono

Módulo de entrenamiento y despliegue **TinyML (`PyTorch` → C++ `int8` estático, `< 4 KB` en flash)** para el **`ESP32-S3-DevKitC-1` (`U_S3`)** conectado al `DOIT ESP32 v1` (`U1`) por el puente `UART2` de `J_BUS`.

## Arquitectura del Sistema

```mermaid
flowchart LR
    Phone["Teléfono (App / WebSocket)<br/>Ruta: waypoints (heading, dist)"] -->|"Wi-Fi AP 192.168.4.1:81"| S3
    U1["U1: DOIT ESP32 v1<br/>2× VL53L0X + MPU6050"] -->|"UART2 (J_BUS:10) TEL:front,rear,hdg"| S3["ESP32-S3-DevKitC-1<br/>TinyML INT8 MLP (8→24→16→4)"]
    S3 -->|"$TINYML,lin,steer,state (J_BUS:8)"| U1
    S3 -->|"Clamp de seguridad (<85 mm STOP)"| U1
```

## Vector de Entrada (`8` features) y Salida (`4` clases)

- **Entradas normalizadas (`[-1, 1]` / `[0, 1]`):**
  1. `tof_front_norm` (`VL53L0X` frontal `0x30`, `0..2000 mm`)
  2. `tof_rear_norm` (`VL53L0X` trasero `0x29`, `0..2000 mm`)
  3. `d_tof_front_dt` (velocidad de acercamiento frontal `mm/s`, acotada a `±1200 mm/s`)
  4. `d_tof_rear_dt` (velocidad de acercamiento trasera `mm/s`)
  5. `tof_front_min3` (mínimo deslizante de 3 lecturas para filtrar picos)
  6. `sin(heading_err)` (error angular respecto al waypoint actual del teléfono)
  7. `cos(heading_err)`
  8. `route_speed_norm` (velocidad crucero solicitada por la ruta `[0..1]`)

- **Clases de salida:**
  - `0: FOLLOW_ROUTE` — Vía libre; sigue el rumbo del waypoint recibido desde el teléfono.
  - `1: CAUTION_SLOW` — Obstáculo aproximándose (`~180–450 mm`); reduce velocidad y verifica.
  - `2: AVOID_TURN` — Obstáculo frontal bloqueando paso; gira en sitio hacia el lado despejado (o retrocede brevemente solo si `tof_rear >= 140 mm`).
  - `3: EMERGENCY_STOP` — Obstáculo crítico (`< 90 mm` frontal o encerrado adelante/atrás); freno activo inmediato.

## Uso Rápido

```bash
# 1. Generar dataset sintético realista (o ingerir CSV real de telemetría)
.venv/bin/python software/ai_training/tinyml_esp32s3/dataset_builder.py --samples 12000

# 2. Entrenar MLP compacto en PyTorch
.venv/bin/python software/ai_training/tinyml_esp32s3/train_tinyml.py

# 3. Cuantizar a INT8 y exportar headers C++ + sketch ESP32-S3
.venv/bin/python software/ai_training/tinyml_esp32s3/export_esp32s3_int8.py

# 4. Ejecutar suite de verificación
.venv/bin/python -m unittest discover -s software/ai_training/tinyml_esp32s3/tests -v
```
