# Entrenar con la misma cámara del robot

La mejor forma de reducir el sesgo de dominio es **entrenar con imágenes tomadas por la cámara real**, a la altura, inclinación, iluminación y distancia de trabajo del robot. El flujo de captura/anotación está implementado en Windows y se verificó la detección de cámaras; el entrenamiento `robot_vision` está en curso y sus métricas aún no se han validado.

> Importante: ningún modelo es 100 % libre de errores o sesgos. Lo que sí se puede hacer es reducir el sesgo con datos diversos, clases equilibradas, etiquetas revisadas y una validación separada. Las métricas deben interpretarse por clase, no solo con el promedio.

## 1. Verificar la cámara

```powershell
.\.venv\Scripts\python.exe software\ai_training\training\capture_camera_frames.py --list-cameras
```

En este equipo se detectaron las cámaras **0 (1280x720)** y **1 (640x480)**. Usa el índice que corresponda a la cámara que irá montada en el robot.

## 2. Capturar imágenes

### Modo interactivo

```powershell
.\.venv\Scripts\python.exe software\ai_training\training\capture_camera_frames.py --camera 0
```

Controles: `s` guardar, `a` activar captura automática, `q` salir. La ventana muestra el número de capturas y el cambio entre fotogramas para evitar duplicados.

### Modo automático sin pantalla

```powershell
.\.venv\Scripts\python.exe software\ai_training\training\capture_camera_frames.py --camera 0 --no-display --interval 0.7 --duration 240 --out work\camera_capture\sesion1
```

Guarda una imagen cada 0.7 s durante 4 minutos, omitiendo fotogramas casi idénticos (`--min-diff`).

### Cámara del robot por stream

```powershell
.\.venv\Scripts\python.exe software\ai_training\training\capture_camera_frames.py --source "http://192.168.1.50:8080/video" --out work\camera_capture\robot1
```

La URL depende del servidor de vídeo de la Raspberry Pi/ESP32-CAM.

### Qué capturar

- **300–500 imágenes** como mínimo, con la cámara en la posición real del robot.
- Personas de frente, de lado, de espaldas, cerca y lejos; piernas y pies en primer plano.
- Zapatos de distintos colores, suelos, sombras y luces.
- Mochilas y sillas en distintas posiciones, incluidas sillas parcialmente ocultas.
- **20–30 % de imágenes negativas**: pasillos, paredes, suelo, manos, objetos que no son objetivo. Esto reduce falsos positivos.
- Evita fotos de internet con marcas de agua, imágenes repetidas o recortes de producto como único dato.

## 3. Anotar y revisar

```powershell
.\.venv\Scripts\python.exe software\ai_training\training\annotate_camera_frames.py --source work\camera_capture\sesion1
```

Clases: `0=person`, `1=shoe`, `2=backpack`, `3=chair`.

| Tecla | Acción |
| :--- | :--- |
| `0`–`3` | Seleccionar clase para la próxima caja |
| arrastrar | Dibujar caja |
| `s` | Guardar |
| `n` / `p` | Siguiente / anterior |
| `d` | Borrar última caja |
| `c` | Borrar todas |
| `q` | Guardar y salir |

Las etiquetas quedan en `work/camera_capture/sesion1/labels/*.txt`. Una etiqueta vacía es un **negativo duro** válido.

> No uses las etiquetas automáticas de `dataset_indoor`: la corrida anterior puso zapatos, manos y piernas como “person” y no son seguras para entrenar.

## 4. Importar al dataset

```powershell
.\.venv\Scripts\python.exe software\ai_training\training\import_camera_frames.py --source work\camera_capture\sesion1 --val-fraction 0.2
```

El importador:

- Solo copia imágenes que tengan etiqueta revisada.
- Deduplica por hash.
- Reparte 80/20 en `dataset_robot/images/{train,val}`.
- Valida clases 0–3 y coordenadas normalizadas.

> **Limitación:** el reparto 80/20 es aleatorio por archivo (`seed=42`). Para un test honesto, captura una sesión separada y úsala como validación/test; no mezcles fotogramas casi idénticos de la misma sesión entre train y val. Revisa también el conteo por clase en `train` y `val`: el split aleatorio no garantiza que las 4 clases estén representadas.

## 5. Reentrenar

```powershell
.\.venv\Scripts\python.exe software\ai_training\training\train_indoor_yolo.py --data dataset_robot\data.yaml --model yolo11n.pt --epochs 20 --imgsz 512 --batch 16 --device cpu --workers 0 --patience 8 --lr0 0.001 --freeze 0 --cls-pw 0.5 --cache ram --name robot_vision
```

- `--cls-pw 0.5` compensa el desbalance entre persona/zapato/mochila/silla.
- `--cache ram` acelera la carga si hay RAM suficiente.
- `--name` debe ser único: `train_indoor_yolo.py` usa `exist_ok=False`. Si la carpeta `runs/detect/robot_vision` ya existe, usa otro nombre o elimina la corrida anterior.
- El mejor modelo queda en `software/ai_training/runs/detect/robot_vision/weights/best.pt`.
- Copia el checkpoint al nombre que espera la demo:
  ```powershell
  Copy-Item software\ai_training\runs\detect\robot_vision\weights\best.pt software\ai_training\models\robot_vision_best.pt
  ```

## 6. Evaluar sin autoengañarse

```powershell
.\.venv\Scripts\python.exe software\ai_training\training\evaluate_robot_model.py --model software\ai_training\runs\detect\robot_vision\weights\best.pt --data dataset_robot\data.yaml --imgsz 512 --name robot_vision_eval
```

Revisa:

- Métricas **por clase** (`per_class_metrics.md`).
- Matriz de confusión y curvas PR en la carpeta de validación.
- Falsos positivos de silla/mochila y falsos negativos de zapato.
- Predicciones sobre fotos reales de la cámara, no solo sobre el set de validación.

## 7. Probar en vivo con ToF

```powershell
.\.venv\Scripts\python.exe software\ai_training\training\robot_camera_tof_demo.py --model software\ai_training\models\robot_vision_best.pt --source 0 --tof-port COM5
```

> La demo espera 3 zonas ToF (`izquierda`, `centro`, `derecha`); el firmware actual expone 2 (frontal/trasero o 2 frontales). No es plug-and-play: adapta el contrato de sensores antes de probar con el robot real. Además, la demo solo usa la clase `shoe` del modelo; para sillas usa `--chairs` (COCO). Ver [`GUIA_ENTRENAMIENTO_YOLO.md`](GUIA_ENTRENAMIENTO_YOLO.md), sección 6.4.

El ToF no se entrena con imágenes: se calibra con distancias reales.

```powershell
.\.venv\Scripts\python.exe software\ai_training\tof\tof_calibration.py collect --port COM5 --out work\tof_real.csv --keys
.\.venv\Scripts\python.exe software\ai_training\tof\tof_calibration.py train --data work\tof_real.csv --out software\ai_training\tof\tof_model.json
```

## 8. Exportar a la Raspberry Pi

```powershell
.\.venv\Scripts\python.exe software\ai_training\training\03_optimize_export.py --weights software\ai_training\runs\detect\robot_vision\weights\best.pt --format ncnn --imgsz 320 --output-dir software\ai_training\models\robot_vision_ncnn_model
```

> `03_optimize_export.py` borra `--output-dir` si ya existe. Exporta a una ruta nueva y conserva una copia del modelo activo antes de reemplazar.

Antes de mover motores: prueba con las ruedas levantadas, la parada de emergencia accesible y el ToF calibrado.
