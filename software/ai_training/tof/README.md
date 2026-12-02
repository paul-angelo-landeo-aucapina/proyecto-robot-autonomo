# Calibración ToF para obstáculos (`tof/`)

Los sensores **VL53L0X** no se entrenan con YOLO: se calibran sus umbrales de distancia y su filtro temporal con muestras etiquetadas como `libre` (0) u `obstáculo` (1). El resultado es `tof_model.json`, consumido por la demo integrada.

## Archivos

| Archivo | Descripción |
| :--- | :--- |
| `tof_calibration.py` | Genera datos sintéticos, graba por puerto serie, entrena umbrales y reproduce decisiones. |
| `tof_model.json` | Modelo activo: `caution_cm`, `critical_cm`, filtro temporal y métricas. |

## Flujo con hardware real

La Raspberry Pi o el ESP32 deben enviar por USB serie una línea JSON por lectura:

```json
{"izquierda": 42.1, "centro": 18.0, "derecha": 90.0}
```

```powershell
# Grabar: pulsa L para libre y O para obstáculo mientras mueves sillas/zapatos
.\.venv\Scripts\python.exe software\ai_training\tof\tof_calibration.py collect --port COM5 --out work\tof_real.csv --keys

# Entrenar umbrales
.\.venv\Scripts\python.exe software\ai_training\tof\tof_calibration.py train --data work\tof_real.csv --out software\ai_training\tof\tof_model.json

# Reproducir y revisar decisiones
.\.venv\Scripts\python.exe software\ai_training\tof\tof_calibration.py replay --data work\tof_real.csv --model software\ai_training\tof\tof_model.json
```

## Validación sin hardware

```powershell
.\.venv\Scripts\python.exe software\ai_training\tof\tof_calibration.py simulate --out work\tof_synthetic.csv
.\.venv\Scripts\python.exe software\ai_training\tof\tof_calibration.py train --data work\tof_synthetic.csv --out software\ai_training\tof\tof_model.json
```

La corrida del 2 de diciembre usó **6000 muestras sintéticas** (4800 train / 1200 val) y obtuvo en el conjunto de validación:

| Sensor | Caution | Critical | F1 | Recall | Precision |
| :--- | ---: | ---: | ---: | ---: | ---: |
| Izquierda | 45.5 cm | 25.0 cm | 0.979 | 0.959 | 1.000 |
| Centro | 51.4 cm | 28.3 cm | 0.996 | 0.992 | 1.000 |
| Derecha | 46.5 cm | 25.6 cm | 0.988 | 0.977 | 1.000 |

El `tof_model.json` actual es de validación: **recalíbralo con el robot real** antes de competir.

## Cómo usa las fotos de sillas

Las fotos de aula de `FOTOS/` se usaron para validar el detector COCO de sillas (en el último snapshot: 6/6 imágenes, 19 cajas). Esa detección visual complementa al ToF en `robot_camera_tof_demo.py --chairs`: el ToF detecta patas y objetos bajos; la cámara aporta contexto de silla. El ToF no se entrena con imágenes, sino con distancias medidas.

## Seguridad

- `critical_cm` detiene el robot aunque YOLO no vea nada.
- `caution_cm` activa giro evasivo.
- El filtro temporal exige 3 lecturas consecutivas para ignorar picos/spikes.
- No muevas los motores en pruebas iniciales: usa ruedas levantadas y la demo sin actuadores.
