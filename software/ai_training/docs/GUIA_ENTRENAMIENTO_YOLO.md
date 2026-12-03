# Guía de entrenamiento — YOLO + obstáculos ToF

**Última verificación:** 2 de diciembre de 2026
**Alcance:** detector de zapatos, calibración de obstáculos ToF y fusión cámara + YOLO + ToF.
**Estado:** pipeline ejecutado y reproducible en Windows/CPU. **No es un modelo listo para competir**: faltan imágenes reales tomadas por la cámara del robot y recalibrar el ToF con hardware real.

> Para el detector multiclase actual (`person`, `shoe`, `backpack`, `chair`) y la captura con la cámara real, usa [`GUIA_ENTRENAMIENTO_CAMARA_PROPIA.md`](GUIA_ENTRENAMIENTO_CAMARA_PROPIA.md).

## 0. Resumen y advertencias

| Elemento | Estado | Evidencia |
| :--- | :--- | :--- |
| Detector de zapatos | Bootstrap funcional | `models/robot_shoes_best.pt`, NCNN en `models/robot_shoes_ncnn_model/` |
| Dataset de zapatos | 578 imágenes, 940 cajas | `dataset_shoes/` (494 train / 84 val) |
| Métricas YOLO | mAP50 = 0.805 en validación Fashionpedia | `runs/detect/robot_shoes_final/` |
| Calibración ToF | Umbrales sintéticos, no reales | `tof/tof_model.json` |
| Demo integrada | Visualiza decisiones; **no mueve motores** | `training/robot_camera_tof_demo.py` |
| Integración física | **Incompleta**: firmware con 2 ToF; demo espera 3 zonas | Ver sección 6 |

> **Tres advertencias que condicionan cualquier conclusión:**
> 1. El mAP se mide sobre el split de validación de Fashionpedia, no sobre fotos de la cámara del robot. No es una estimación de precisión en la competencia.
> 2. El modelo ToF se calibró con 6000 muestras sintéticas. Sus métricas verifican el pipeline, no el comportamiento real del VL53L0X.
> 3. La demo calcula y dibuja acciones, pero no envía comandos a los motores. La integración con el firmware actual no es plug-and-play.

---

## 1. Datos disponibles (snapshot verificado)

### 1.1 `dataset_shoes/` — detector de 1 clase (`shoe`)

| Split | Imágenes | Cajas | Composición |
| :--- | ---: | ---: | :--- |
| `train` | 494 | 796 | 476 Fashionpedia (405 con 784 cajas + 71 fondos) + 18 derivadas de `FOTOS/` (9 zapatos con 12 cajas + 9 negativos) |
| `val` | 84 | 144 | 84 Fashionpedia (75 con cajas + 9 fondos) |
| **Total** | **578** | **940** | Sin imágenes de `FOTOS/` en validación |

- Las 18 imágenes derivadas de `FOTOS/` son 9 fotos de zapatos y 9 negativos duros (sillas/aula). La carpeta `FOTOS/` se reorganizó después; por contenido, solo 10 de los 47 archivos actuales están en `dataset_shoes`: 5 zapatos y 5 sillas usadas como negativos.
- El modelo `robot_shoes_final` se entrenó con **493** imágenes de train; el negativo `silla curcuma` se añadió después (494). Reentrena si quieres que el modelo lo incluya.
- El resto de `FOTOS/` (37 archivos) **no está integrado** en `dataset_shoes`.
- `data.yaml` usa `path: .` y rutas relativas. Ultralytics no resuelve `path` contra el YAML sino contra el directorio de trabajo; por eso `train_indoor_yolo.py` genera un YAML temporal con ruta absoluta. No ejecutes `yolo val --data dataset_shoes/data.yaml` desde la raíz: fallará con `images not found`.

### 1.2 `FOTOS/` — material crudo (47 archivos)

| Categoría | Archivos | Uso previsto |
| :--- | ---: | :--- |
| Zapatos (`zapat*`, `pies con zapatos`, `zapatos calzados`) | 23 | 5 en `dataset_shoes`; 23 en `dataset_robot` |
| Mochilas (`mochila*`) | 5 | Clase `backpack` en `dataset_robot` |
| Sillas (`silla*`, `sillas*`) | 7 | 5 como negativos en `dataset_shoes`; 7 en `dataset_robot` |
| Manos (`manos*`) | 10 | Negativos duros en `dataset_robot` |
| Piernas (`piernas*`) | 1 | Contexto de persona en `dataset_robot` |
| Otros (`ruedas de sillas`) | 1 | No usado; contexto de silla |

- No hay duplicados exactos por SHA-256 en el snapshot actual.
- **No uses `FOTOS/` como conjunto de test** si sus imágenes se usaron en entrenamiento. La evaluación debe hacerse con fotos nuevas, tomadas con la cámara montada en el robot.
- `integrate_fotos.py` asigna una caja de marco completo a cualquier archivo que empiece por `zapat*` si no tiene caja manual. Eso es aceptable para un recorte de producto aislado, pero **incorrecto** para una foto de cuerpo completo o una escena. Antes de reejecutarlo, añade cajas manuales en `SHOE_BOXES` o revisa cada etiqueta.

### 1.3 `dataset_indoor/` — no usar tal como está

- 18 imágenes en `train` y 7 en `val`, 11 clases (`person`, `chair`, `dining_table`, etc.).
- Las etiquetas se generaron con autoetiquetado COCO. El propio `build_robot_dataset.py` documenta que ese autoetiquetado mete zapatos, manos y piernas en la clase `person`; no es seguro para entrenar.
- **Decisión:** no entrenar con `dataset_indoor` hasta revisar y corregir todas las etiquetas. Para el caso de uso actual, usar `dataset_shoes` o el dataset multiclase `dataset_robot` (en entrenamiento; revisar sus limitaciones).

### 1.4 `dataset_robot/` — 4 clases, entrenamiento en curso

- Clases: `0 person`, `1 shoe`, `2 backpack`, `3 chair`.
- Lo genera `training/build_robot_dataset.py` con Fashionpedia + `FOTOS/` + COCO 2017.
- **Estado:** dataset generado con **1091 train / 309 val** (person 985/357, shoe 696/148, backpack 334/41, chair 401/147 instancias). El entrenamiento `robot_vision` está en curso; no hay métricas validadas todavía.
- Limitaciones conocidas: muchas imágenes de zapatos/mochilas reciben una caja de marco completo; hay variedades casi idénticas de un mismo zapato repartidas entre train y val (riesgo de fuga). Corrige ambas cosas antes de reportar métricas.
- Flujo recomendado para añadir la cámara real: [`GUIA_ENTRENAMIENTO_CAMARA_PROPIA.md`](GUIA_ENTRENAMIENTO_CAMARA_PROPIA.md).

---

## 2. Protocolo de captura y etiquetado

> Flujo operativo con scripts: [`GUIA_ENTRENAMIENTO_CAMARA_PROPIA.md`](GUIA_ENTRENAMIENTO_CAMARA_PROPIA.md) (captura, anotación, importación). Esta sección resume las reglas que no se deben romper.

1. **Montaje real:** la cámara del URDF está a ~13.1 cm de altura y ~10° hacia abajo. Captura con esa altura, inclinación y distancia al suelo; no uses fotos de moda como sustituto.
2. **Volumen mínimo:** 200–500 imágenes nuevas con la cámara del robot. Incluye zapatos, sillas, mochilas, piernas, paredes y escenas vacías.
3. **Variedad:** distintas iluminaciones (luz natural, fluorescente, sombras), distancias (0.3–3 m), ángulos, tipos de piso y fondos. Al menos 20 % de imágenes sin el objeto de interés (negativos).
4. **Etiquetado:** una caja por objeto visible; no marques objetos ocluidos que no se distingan. Para zapatos, la caja debe cubrir el zapato, no la pierna ni el fondo. El autoetiquetado COCO **no detecta zapatos**; úsalo solo para personas/sillas y revisa siempre.
5. **Control de calidad:** abre una muestra aleatoria de 50 etiquetas y verifica clase, caja y ausencia de duplicados. Corrige antes de entrenar.
6. **Split sin fuga:** separa por escena, sesión o producto, no por archivo. Dos variantes casi idénticas del mismo zapato no pueden estar una en `train` y otra en `val`. Deduplica por hash y, si hace falta, por hash perceptual.
7. **Test reservado:** aparta 50–100 fotos nuevas de la cámara del robot que no se usen ni en train ni en val. Solo ese conjunto mide generalización real.

Formato de etiqueta YOLO (una línea por objeto):

```text
clase xc yc ancho alto
```

Coordenadas normalizadas `[0, 1]`, con `ancho > 0` y `alto > 0`. El nombre del `.txt` debe coincidir con el de la imagen.

---

## 3. Entrenamiento

### 3.1 Preparar Python (Windows)

Desde la raíz del repositorio:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install ultralytics opencv-python pyyaml
```

Para GPU NVIDIA instala el build CUDA de PyTorch y comprueba:

```powershell
.\.venv\Scripts\python.exe -c "import torch; print(torch.__version__, torch.cuda.is_available())"
```

El script usa CPU automáticamente si CUDA no está disponible (`--device auto`).

### 3.2 Validar el dataset

```powershell
.\.venv\Scripts\python.exe software\ai_training\training\train_indoor_yolo.py --data dataset_shoes\data.yaml --validate-only
```

Salida esperada: `Clases: 1 | train: 494 imágenes | val: 84 imágenes` y `Validación correcta`. Si falla, revisa que existan `images/` y `labels/` y que las coordenadas estén normalizadas.

### 3.3 Entrenar desde cero o hacer fine-tuning

Corrida base (Fashionpedia, CPU):

```powershell
.\.venv\Scripts\python.exe software\ai_training\training\train_indoor_yolo.py `
  --data dataset_shoes\data.yaml --model yolo11n.pt `
  --epochs 20 --imgsz 384 --batch 16 --device cpu --workers 0 `
  --patience 5 --name robot_shoes
```

Primera integración de las fotos reales (generó `robot_shoes_fotos`):

```powershell
.\.venv\Scripts\python.exe software\ai_training\training\train_indoor_yolo.py `
  --data dataset_shoes\data.yaml `
  --model software\ai_training\runs\detect\robot_shoes\weights\best.pt `
  --epochs 10 --imgsz 384 --batch 16 --device cpu --workers 0 `
  --patience 5 --lr0 0.0004 --freeze 0 --name robot_shoes_fotos
```

Segundo ajuste (la corrida que produjo el modelo base actual):

```powershell
.\.venv\Scripts\python.exe software\ai_training\training\train_indoor_yolo.py `
  --data dataset_shoes\data.yaml `
  --model software\ai_training\runs\detect\robot_shoes_fotos\weights\best.pt `
  --epochs 6 --imgsz 384 --batch 16 --device cpu --workers 0 `
  --patience 3 --lr0 0.0002 --freeze 0 --name robot_shoes_final
```

- `--freeze 10` (valor por defecto) congela parte del backbone; `--freeze 0` ajusta todas las capas. Para pocas imágenes reales, `freeze 0` con `lr0` bajo evita destruir lo aprendido.
- `--workers 0` es obligatorio en Windows si hay bloqueos de archivos. El script crea un `.runtime_*.yaml` temporal y lo borra al final; si otro proceso lo bloquea, aparece `PermissionError [WinError 32]`. Cierra visores/antivirus y reintenta.
- `seed=42` y `deterministic=True` están fijados en el script.
- `--name` debe ser único: el script usa `exist_ok=False`. Si la carpeta `runs/detect/<name>` ya existe, usa otro nombre o elimina la corrida anterior.
- El mejor checkpoint queda en `software/ai_training/runs/detect/<name>/weights/best.pt`. La carpeta `runs/` está ignorada por Git.

Parámetros por defecto relevantes de `train_indoor_yolo.py`: `epochs=30`, `imgsz=416`, `batch=8`, `patience=8`, `lr0=0.001`, `freeze=10`, `optimizer=AdamW`, aumentos HSV + rotación ±8° + traslación 0.1 + escala 0.3 + flip horizontal 0.5 + mosaic 1.0.

---

## 4. Evaluación: qué significan las métricas

| Run | Datos | Épocas | Precisión | Recall | mAP50 | mAP50-95 | Decisión |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | :--- |
| `robot_shoes` | Fashionpedia | 20 (mejor 11) | 0.763 | 0.757 | 0.784 | 0.436 | Bootstrap |
| `robot_shoes_fotos` | Fashionpedia + primeras fotos | 10 | 0.802 | 0.750 | 0.793 | 0.442 | Integración inicial |
| `robot_shoes_final` | Igual + ajuste fino | 6 (mejor 5) | 0.813 | 0.778 | 0.805 | 0.446 | **Mejor checkpoint de esta corrida (bootstrap)** |
| `robot_shoes_hard` | 4 fotos difíciles sobremuestreadas 10× | 8 (mejor 3) | 0.772 | 0.715 | 0.739 | 0.418 | **Descartado**: quedó por debajo del modelo final |

- La tabla usa la validación final de Ultralytics sobre `best.pt` (84 imágenes, 144 cajas), es decir, el checkpoint seleccionado por fitness (`mAP50-95`), no el máximo de mAP50 de cada época. Una re-ejecución de `val` sobre el mismo split dio `P=0.816, R=0.792, mAP50=0.803, mAP50-95=0.439`; la diferencia es normal por NMS/aumentos de validación. Compara siempre con el mismo protocolo.
- **No interpretes 0.805 como precisión en el robot.** El split es Fashionpedia (fotos de moda), no la cámara a ras de suelo.
- `robot_shoes_hard` demuestra que sobremuestrear 4 fotos difíciles no compensa la falta de datos reales. No repitas ese experimento sin un test limpio.
- La validación contiene 9 imágenes de fondo (sin cajas). Sirven para medir falsos positivos; no las elimines.

### Criterios de aceptación propuestos (no medidos aún)

| Prueba | Criterio propuesto |
| :--- | :--- |
| Zapatos, test de cámara real 0.3–2 m | Recall ≥ 0.90, precisión ≥ 0.85 |
| Fondos/negativos | ≤ 1 falso positivo por 100 fotogramas |
| Sillas y mochilas (si hay modelo multiclase) | Recall ≥ 0.85 por clase |
| ToF en zona crítica | 0 fallos en 30 aproximaciones reales |
| ToF en zona libre | ≤ 5 % de paradas falsas |
| Raspberry Pi Zero 2 W | ≥ 5 FPS y latencia de decisión ≤ 200 ms |

Estos valores son un punto de partida; ajústalos tras medir el robot real. Un modelo "perfecto" no existe: el objetivo es cumplir criterios medibles y fallar de forma segura.

---

## 5. Exportar a NCNN para la Raspberry Pi

```powershell
.\.venv\Scripts\python.exe software\ai_training\training\03_optimize_export.py `
  --weights software\ai_training\models\robot_shoes_best.pt `
  --format ncnn --imgsz 320 `
  --output-dir software\ai_training\models\robot_shoes_ncnn_model_320
```

- **El exportador borra `--output-dir` si ya existe** (`shutil.rmtree`). Exporta a una ruta nueva, verifica y solo entonces reemplaza la carpeta activa.
- Verifica que existan `model.ncnn.param` y `model.ncnn.bin`, y que `metadata.yaml` indique `imgsz: [320, 320]` y `names: {0: shoe}`.
- Copia la carpeta a la Pi y pruébala con imágenes reales antes de mover motores. Mide FPS y latencia; el modelo `.pt` no se usa en la Pi.
- La demo usa `--imgsz 384` por defecto, pero el NCNN se exportó a 320. Para comparar, usa `--imgsz 320` o exporta a 384; no mezcles resoluciones al medir.

---

## 6. Calibración ToF y contrato de integración

### 6.1 Qué se calibra y qué se deriva

Los VL53L0X no se entrenan con YOLO. `tof_calibration.py` ajusta un umbral por sensor con muestras etiquetadas `libre=0` / `obstáculo=1`:

- `caution_cm`: percentil 95 de las muestras positivas (donde ese sensor es el más cercano) + 2 cm, con mínimo 8 cm; después se suma otro margen de 2 cm con los valores por defecto (`--safety-margin 8`). Es el umbral que dispara evasión.
- `critical_cm`: **no se aprende**; se deriva como `max(6, 0.55 × caution_cm)`. Es una banda de parada.
- `raw_thresholds_cm`: umbral antes de los márgenes, para auditoría.

El JSON actual (`tof/tof_model.json`) resume la corrida sintética:

| Sensor | Caution | Critical | F1 val | Recall val | Precision val |
| :--- | ---: | ---: | ---: | ---: | ---: |
| Izquierda | 45.5 cm | 25.0 cm | 0.979 | 0.959 | 1.000 |
| Centro | 51.4 cm | 28.3 cm | 0.996 | 0.992 | 1.000 |
| Derecha | 46.5 cm | 25.6 cm | 0.988 | 0.977 | 1.000 |

**Estas métricas son sintéticas y están sesgadas al alza:** el simulador separa obstáculos (8–48 cm) de espacio libre (80–120 cm), así que un umbral intermedio acierta casi siempre. No son evidencia de precisión real. Además, el simulador define "obstáculo" hasta 48 cm; por eso `caution` queda cerca de 50 cm. Si etiquetas como obstáculo solo lo que está a la distancia de frenado real, los umbrales cambiarán.

### 6.2 Captura real

La Pi o el ESP32 deben enviar una línea JSON por lectura. **El firmware actual envía `TEL:<front_mm>,<rear_mm>,...`; para usar este comando tal cual, añade un adaptador que emita el JSON de 3 zonas o adapta el colector.**

```json
{"izquierda": 42.1, "centro": 18.0, "derecha": 90.0}
```

```powershell
# Grabar: L = libre, O = obstáculo, Q = terminar (Windows; usa msvcrt)
.\.venv\Scripts\python.exe software\ai_training\tof\tof_calibration.py collect `
  --port COM5 --out work\tof_real.csv --keys

# Entrenar umbrales
.\.venv\Scripts\python.exe software\ai_training\tof\tof_calibration.py train `
  --data work\tof_real.csv --out software\ai_training\tof\tof_model.json

# Reproducir decisiones
.\.venv\Scripts\python.exe software\ai_training\tof\tof_calibration.py replay `
  --data work\tof_real.csv --model software\ai_training\tof\tof_model.json
```

Protocolo mínimo de captura real:

1. 3 sensores, 6 distancias (10, 25, 50, 100, 150, 200 cm), 3 materiales (pared, silla metálica, zapato) y 2 condiciones de luz.
2. Al menos 200 muestras por clase y sensor; idealmente 1000+.
3. Etiqueta `obstáculo` solo cuando el robot deba frenar/evitar; no etiquetes "cerca" como obstáculo si la intención es pasar de largo.
4. Separa la validación por sesión de captura, no por fila. Si mezclas filas de la misma sesión, la métrica se infla. `tof_calibration.py train` hace un split aleatorio 80/20 por fila (`seed=42`); para un split por sesión, graba dos CSV y divide las filas antes de entrenar o añade `--val-data` al script.
5. Revisa el `replay` antes de confiar en el JSON.

### 6.3 Filtro temporal y prioridad

- `temporal_filter`: ventana 5, mínimo 3 lecturas consecutivas. `expire_seconds` se guarda en el JSON pero **la demo no lo usa**.
- La zona crítica se evalúa de inmediato; la zona de precaución requiere 3 lecturas consecutivas (la demo fija la distancia efectiva a `caution` cuando se cumple).
- Prioridad de `decide()`: centro crítico → `DETENER_OBSTACULO`; centro en precaución → `EVITAR_FRONTAL`; ambos laterales críticos → `DETENER_ATRAPADO`; lateral en precaución → giro contrario; si no, `AVANZAR`.
- La demo no usa el ToF trasero. El firmware sí lo usa para el retroceso.

### 6.4 Gap hardware/software (importante)

El firmware actual expone **2 sensores**:

- Variante `esp32doit-devkit-v1` (AJV-PiZero v3.1): frontal + trasero (`TOF_FRONT_REAR_LAYOUT = true`), telemetría `TEL:<front_mm>,<rear_mm>,...`.
- Variante por defecto `esp32-s3-devkitc-1` (AJV v2.0): 2 frontales a ±20° (`TOF_FRONT_REAR_LAYOUT = false`).

La demo y `tof_model.json` esperan **3 zonas** (`izquierda`, `centro`, `derecha`). Por tanto, **la demo no se conecta al firmware actual sin un adaptador**. Opciones:

1. **Recomendada:** definir un único contrato de 2 zonas (`front_mm`, `rear_mm`) y adaptar la demo/runtime; el frente gobierna la parada y el trasero el retroceso.
2. Si el hardware tiene 2 frontales ±20°: mapear `izquierda`/`derecha` a los sensores y usar `centro = min(izquierda, derecha)` como centro virtual conservador. No es equivalente a un tercer sensor, pero permite probar la fusión.
3. Si se añade un tercer VL53L0X físico: actualizar firmware, telemetría, calibración y demo a la vez.

No mezcles los umbrales del firmware (`180 mm` precaución / `80 mm` crítica) con los del JSON (`~455–514 mm` / `~250–283 mm`). Son calibraciones distintas. Antes de mover motores, unifica una sola tabla de umbrales y valida la distancia de frenado real.

---

## 7. Demo integrada cámara + YOLO + ToF

```powershell
# Cámara de la laptop, con sillas COCO opcionales
.\.venv\Scripts\python.exe software\ai_training\training\robot_camera_tof_demo.py `
  --model software\ai_training\models\robot_shoes_best.pt --source 0 --chairs

# Robot por serie y guardando vídeo
.\.venv\Scripts\python.exe software\ai_training\training\robot_camera_tof_demo.py `
  --model software\ai_training\models\robot_shoes_best.pt `
  --source 0 --tof-port COM5 --save work\demo_robot.mp4

# Sin pantalla, sobre una carpeta de imágenes
.\.venv\Scripts\python.exe software\ai_training\training\robot_camera_tof_demo.py `
  --model software\ai_training\models\robot_shoes_best.pt `
  --source dataset_shoes\images\val --no-display --save work\demo_val --max-frames 50
```

> El valor por defecto de `--model` en el script puede apuntar a `robot_vision_best.pt` (modelo multiclase en preparación). Si ese archivo no existe, pasa `--model software\ai_training\models\robot_shoes_best.pt` explícitamente. No confundas un error de ruta con un fallo del detector.

- `--save` genera un vídeo si la fuente es cámara/vídeo, y una carpeta de JPG si es imagen/carpeta.
- `--tof-csv work/tof_real.csv` reproduce una captura sin hardware.
- `--chairs` usa `yolo11n.pt` (COCO, clase 56 = silla). Es una señal secundaria: puede tener falsos positivos; el ToF sigue siendo la fuente principal para obstáculos bajos.
- `validate_fotos_pipeline.py` clasifica como "aula" todo archivo que no empiece por `zapat*`. Con la `FOTOS/` actual (manos, mochilas), su resumen no es un benchmark válido; úsalo solo como smoke test y revisa las imágenes anotadas.
- La fusión da prioridad al ToF: una parada crítica detiene aunque YOLO no vea nada. Si el ToF está en precaución, la maniobra ToF manda sobre silla/zapato.
- El detector de la demo filtra solo la clase `shoe`; las sillas se detectan con `--chairs` (COCO). Un modelo multiclase (person/shoe/backpack/chair) **no aporta personas/mochilas a la fusión** sin adaptar `fuse_action`; hoy la seguridad de personas depende del ToF y del runtime de navegación.
- **La demo no envía comandos a los motores.** Solo lee el puerto ToF y muestra la acción. Para actuación real usa `software/core_control/robot_runtime.py` (que hoy detecta clases COCO de interior y usa ToF frontal/trasero, no el modelo de zapatos) o integra explícitamente la fusión en el firmware/runtime.
- `software/ai_training/training/rpi_zero2w_vision_node.py` es un nodo de seguimiento de personas con ToF frontal/trasero y UART al ESP32; no es el detector de zapatos y no usa las 3 zonas.

---

## 8. Checklist antes de competir

- [ ] Auditar `dataset_shoes` o `dataset_robot`: 0 cajas fuera de rango, 0 clases inválidas, 0 imágenes sin etiqueta donde debería haberla.
- [ ] Verificar que no hay duplicados/near-duplicates entre train y val; separar por escena o producto.
- [ ] Reservar un test nuevo de 50–100 fotos con la cámara del robot y no usarlo durante el entrenamiento.
- [ ] Reentrenar con esas fotos y reportar métricas del test, no de Fashionpedia.
- [ ] Revisar la matriz de confusión y los falsos positivos sobre fondos/sillas/manos.
- [ ] Calibrar el ToF con obstáculos reales y verificar `critical_cm` con el robot a velocidad de operación.
- [ ] Unificar los umbrales ToF del firmware y de la demo; documentar la tabla final.
- [ ] Resolver el contrato de 2 vs 3 sensores antes de conectar la demo al robot.
- [ ] Exportar NCNN a 320 (o 384) y medir FPS/latencia en la Pi Zero 2 W.
- [ ] Probar con las ruedas levantadas, parada de emergencia accesible y límite de velocidad bajo.
- [ ] Registrar versión de dataset, modelo, umbrales y fecha en el reporte de la corrida.

---

## 9. Errores y sesgos que hay que evitar

| Error | Consecuencia | Corrección |
| :--- | :--- | :--- |
| Evaluar con imágenes de entrenamiento o `FOTOS/` ya usadas | Métricas infladas | Test nuevo de cámara real, separado por escena |
| Comparar mAP de validaciones distintas | Decisiones falsas | Fijar split y protocolo; reportar el mismo test |
| Confiar en el F1 sintético del ToF | Paradas falsas o tardías en el robot | Recalibrar con hardware y distancias reales |
| Usar marcos completos como caja de zapato | El modelo aprende fondo/pierna | Cajas manuales ajustadas al zapato |
| Mezclar variedades casi idénticas en train/val | Fuga de datos | Agrupar por producto/escena y deduplicar |
| Conectar la demo de 3 zonas al firmware de 2 | Comportamiento impredecible | Adaptador o contrato único de sensores |
| Suponer que la demo mueve motores | Pruebas de movimiento sin control | Usar `core_control/robot_runtime.py` o integrar actuadores explícitamente |
| Entrenar `dataset_indoor` autoetiquetado | Etiquetas incorrectas (manos/piernas como persona) | Revisar etiquetas o no usarlo |

---

## 10. Artefactos y reproducibilidad

| Artefacto | Ruta |
| :--- | :--- |
| Modelo PyTorch estable | `software/ai_training/models/robot_shoes_best.pt` |
| Modelo NCNN 320 | `software/ai_training/models/robot_shoes_ncnn_model/` |
| Run final (curvas, matriz, `results.csv`) | `software/ai_training/runs/detect/robot_shoes_final/` |
| Dataset de zapatos | `dataset_shoes/` |
| Modelo ToF activo | `software/ai_training/tof/tof_model.json` |
| Demo de fusión | `software/ai_training/training/robot_camera_tof_demo.py` |
| Reporte de la corrida | `software/ai_training/docs/REPORTE_ENTRENAMIENTO_2026-12-02.md` |

Los runs y pesos grandes están excluidos de Git; se regeneran con los comandos de esta guía.
