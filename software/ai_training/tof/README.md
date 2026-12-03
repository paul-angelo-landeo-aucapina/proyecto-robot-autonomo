# Calibración ToF para obstáculos (`tof/`)

Los sensores **VL53L0X** no se entrenan con YOLO: se calibran sus umbrales de distancia y su filtro temporal con muestras etiquetadas como `libre` (0) u `obstáculo` (1). El resultado es `tof_model.json`, consumido por la demo integrada.

## Archivos

| Archivo | Descripción |
| :--- | :--- |
| `tof_calibration.py` | Genera datos sintéticos, graba por puerto serie, ajusta umbrales y reproduce decisiones. |
| `tof_model.json` | Modelo activo: `caution_cm`, `critical_cm`, filtro temporal y métricas. |

## Contrato de datos

La Raspberry Pi o el ESP32 deben enviar por USB serie una línea JSON por lectura. **Para usar esta demo**, el emisor debe cumplir este formato:

```json
{"izquierda": 42.1, "centro": 18.0, "derecha": 90.0}
```

> **Gap hardware/software:** el firmware actual expone **2 sensores** (`TEL:<front_mm>,<rear_mm>,...` o 2 frontales ±20°), no 3. La demo y este modelo esperan 3 zonas. No es plug-and-play: define un contrato de 2 zonas o añade un adaptador/tercer sensor antes de conectar la demo al robot. Para telemetría `TEL:` puedes usar `software/deployment/linux/tof_obstacle_monitor_linux.py --mode serial` o adaptar el colector. Ver [`../docs/GUIA_ENTRENAMIENTO_YOLO.md`](../docs/GUIA_ENTRENAMIENTO_YOLO.md), sección 6.4.

## Flujo con hardware real

```powershell
# Grabar: pulsa L para libre y O para obstáculo mientras mueves sillas/zapatos.
# --keys usa msvcrt: solo funciona en consola Windows.
.\.venv\Scripts\python.exe software\ai_training\tof\tof_calibration.py collect `
  --port COM5 --out work\tof_real.csv --keys

# Entrenar umbrales
.\.venv\Scripts\python.exe software\ai_training\tof\tof_calibration.py train `
  --data work\tof_real.csv --out software\ai_training\tof\tof_model.json

# Reproducir y revisar decisiones
.\.venv\Scripts\python.exe software\ai_training\tof\tof_calibration.py replay `
  --data work\tof_real.csv --model software\ai_training\tof\tof_model.json
```

En Linux no existe `msvcrt`: usa capturas con `--label 0` y `--label 1`, o adapta la lectura de teclas.

Protocolo mínimo:

1. Al menos 200 muestras por clase y sensor (ideal 1000+), con distancias de 10, 25, 50, 100, 150 y 200 cm.
2. Materiales y superficies distintos (pared, silla metálica, zapato, moqueta) y dos condiciones de luz.
3. Etiqueta `obstáculo` solo cuando el robot deba frenar/evitar; no etiquetes "cerca" si la intención es pasar de largo.
4. Separa train/val por sesión de captura, no por fila, para evitar métricas infladas.
5. Repite `replay` y verifica que las decisiones coinciden con lo esperado antes de mover motores.

> **Limitación del script:** `train` hace un split aleatorio determinista 80/20 por fila (`seed=42`). Para separar por sesión de captura, graba dos CSV y divide las filas antes de entrenar, o añade un `--val-data` al script. Un split aleatorio por fila puede inflar las métricas si hay ráfagas de la misma sesión.

## Validación sin hardware

```powershell
.\.venv\Scripts\python.exe software\ai_training\tof\tof_calibration.py simulate --out work\tof_synthetic.csv
.\.venv\Scripts\python.exe software\ai_training\tof\tof_calibration.py train --data work\tof_synthetic.csv --out software\ai_training\tof\tof_model.json
```

La corrida del 2 de diciembre usó **6000 muestras sintéticas** (4800 train / 1200 val) y obtuvo:

| Sensor | Caution | Critical | F1 | Recall | Precision |
| :--- | ---: | ---: | ---: | ---: | ---: |
| Izquierda | 45.5 cm | 25.0 cm | 0.979 | 0.959 | 1.000 |
| Centro | 51.4 cm | 28.3 cm | 0.996 | 0.992 | 1.000 |
| Derecha | 46.5 cm | 25.6 cm | 0.988 | 0.977 | 1.000 |

**Estas métricas son sintéticas y no son evidencia de precisión real.** El simulador separa obstáculos (8–48 cm) de espacio libre (80–120 cm); un umbral intermedio acierta casi siempre. Además, el simulador define "obstáculo" hasta 48 cm, por eso `caution` queda cerca de 50 cm. Recalibra con el robot real antes de competir.

## Cómo se calculan los umbrales

- `caution_cm`: percentil 95 de las muestras positivas donde ese sensor es el más cercano, + 2 cm, con mínimo 8 cm; después se suma otro margen de 2 cm con los valores por defecto (`--safety-margin 8`).
- `critical_cm`: **no se aprende**; se deriva como `max(6, 0.55 × caution_cm)`.
- `raw_thresholds_cm`: valor antes de los márgenes, para auditoría.
- `temporal_filter`: ventana 5, mínimo 3 lecturas consecutivas. `expire_seconds` se guarda pero la demo no lo usa.

## Cómo usa las fotos de sillas

Las fotos de aula de `FOTOS/` se usaron para validar el detector COCO de sillas y como negativos duros del detector de zapatos. Esa detección visual complementa al ToF en `robot_camera_tof_demo.py --chairs`: el ToF detecta patas y objetos bajos; la cámara aporta contexto de silla. El ToF no se entrena con imágenes, sino con distancias medidas. La validación de sillas es un smoke test, no un benchmark: una imagen de aula produjo un falso positivo de zapato a 0.702.

## Seguridad

- `critical_cm` detiene el robot aunque YOLO no vea nada. La zona crítica se evalúa de inmediato; la precaución exige 3 lecturas consecutivas.
- `caution_cm` activa giro evasivo. El filtro temporal exige 3 lecturas consecutivas para ignorar picos.
- **No mezcles** estos umbrales con los del firmware (`180 mm` precaución / `80 mm` crítica). Son calibraciones distintas; unifica una sola tabla antes de mover motores.
- No muevas los motores en pruebas iniciales: usa ruedas levantadas y la demo sin actuadores.
