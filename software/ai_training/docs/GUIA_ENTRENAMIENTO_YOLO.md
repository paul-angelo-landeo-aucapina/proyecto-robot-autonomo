# Entrenar detector YOLO para interiores

## Estado inicial

dataset_indoor/data.yaml define 11 clases y usa una ruta portable. Al comenzar esta tarea no había imágenes ni etiquetas dentro de dataset_indoor; train_indoor_yolo.py validará y detendrá el entrenamiento con un diagnóstico si los datos faltan.

## Preparar Python en Windows

Desde la raíz del repositorio, en PowerShell, ejecuta:

    py -3.13 -m venv .venv
    .\.venv\Scripts\python.exe -m pip install --upgrade pip
    .\.venv\Scripts\python.exe -m pip install ultralytics opencv-python pyyaml

Para entrenar con GPU NVIDIA, instala el build CUDA de PyTorch para Windows siguiendo el selector oficial de PyTorch y comprueba que torch.cuda.is_available() sea True. El script usa CPU automáticamente cuando CUDA no está disponible.

## Importar imágenes descargadas

Coloca imágenes descargadas en una carpeta, por ejemplo work\imagenes_descargadas, y ejecuta:

    .\.venv\Scripts\python.exe software\ai_training\training\autolabel_images.py --source work\imagenes_descargadas

El modelo COCO incluido genera pseudo-etiquetas para person, backpack, suitcase, bottle, chair, couch, potted_plant, bed, dining_table, tv y laptop. Solo importa imágenes con detecciones y las reparte entre entrenamiento y validación. Revisa y corrige cada etiqueta: el modelo puede omitir objetos o marcar cajas incorrectas. Evita poner capturas casi idénticas en ambos conjuntos.

Para imágenes que ya estén anotadas en formato YOLO, la estructura requerida es:

    dataset_indoor/
      images/train/    labels/train/
      images/val/      labels/val/

Cada etiqueta comparte el nombre base de su imagen y contiene líneas clase x_centro y_centro ancho alto, con coordenadas normalizadas entre 0 y 1 e IDs de clase de 0 a 10, según dataset_indoor/data.yaml.

## Capturar con laptop o robot

Conecta una cámara USB/laptop. Pulsa s para guardar la detección actual, a para alternar capturas automáticas y q para salir.

    .\.venv\Scripts\python.exe software\ai_training\training\01_dataset_collector.py --source 0

Si la cámara predeterminada no abre, prueba --source 1. Para una cámara del robot accesible como stream HTTP o RTSP:

    .\.venv\Scripts\python.exe software\ai_training\training\01_dataset_collector.py --source "http://IP_DEL_ROBOT:8080/video"
    .\.venv\Scripts\python.exe software\ai_training\training\01_dataset_collector.py --source "rtsp://IP_DEL_ROBOT:8554/stream"

El endpoint debe corresponder al servidor de vídeo instalado en la Raspberry Pi; esas URL son ejemplos. Captura con la cámara a la altura y ángulo reales del robot, usando pisos, iluminación, distancias, posiciones y escenas distintas. El recolector también auto-etiqueta con el modelo COCO; revisa las etiquetas después.

## Validar y entrenar

Valida datos sin iniciar una corrida:

    .\.venv\Scripts\python.exe software\ai_training\training\train_indoor_yolo.py --validate-only

Después de completar train y val con imágenes anotadas:

    .\.venv\Scripts\python.exe software\ai_training\training\train_indoor_yolo.py --epochs 30 --imgsz 416 --batch 8

Se informa si PyTorch usa CPU o GPU. El mejor checkpoint queda en software/ai_training/runs/detect/robot_indoor/weights/best.pt. Revisa curvas, matriz de confusión, métricas y predicciones de muestra antes de considerarlo apto. La carpeta runs está excluida de Git.

## Exportar y probar

El exportador actual puede borrar su carpeta de destino si ya existe. Usa una ruta nueva dentro de la corrida para preservar el modelo NCNN que ya está en uso:

    .\.venv\Scripts\python.exe software\ai_training\training\03_optimize_export.py --weights software\ai_training\runs\detect\robot_indoor\weights\best.pt --format ncnn --imgsz 256 --output-dir software\ai_training\runs\detect\robot_indoor\export_ncnn

Prueba el checkpoint .pt en PC y la carpeta NCNN en Raspberry Pi con imágenes representativas. Compara cajas y clases con las anotaciones revisadas antes de desplegar al robot.

---

# Entrenamiento ejecutado: zapatos + obstáculos ToF

Esta sección documenta la corrida que sí se ejecutó en Windows el 2 de diciembre de 2026. No requiere GPU.

## 1. Dataset de zapatos usado

`dataset_indoor` seguía sin imágenes, así que se creó un dataset inicial de zapatos a partir de **Fashionpedia 4 categories** (licencia CC BY 4.0), descargado bajo demanda desde Hugging Face:

    .\.venv\Scripts\python.exe software\ai_training\training\build_shoe_dataset.py --max-shoes 480 --max-background 80 --workers 16

Resultado: **560 imágenes** (476 train / 84 val), **784 cajas** de la clase `shoe`, 40 MB. El script `build_shoe_dataset.py` convierte las cajas COCO a formato YOLO y añade imágenes de fondo sin zapatos para reducir falsos positivos.

Limitación importante: son fotos de moda, no la perspectiva baja de la cámara del robot. Sirven para validar el pipeline y tener un detector inicial; antes de competir hay que capturar imágenes reales a la altura del robot y reentrenar.

## 2. Entrenamiento YOLO ejecutado

    .\.venv\Scripts\python.exe software\ai_training\training\train_indoor_yolo.py --data dataset_shoes\data.yaml --model yolo11n.pt --epochs 20 --imgsz 384 --batch 16 --device cpu --workers 0 --patience 5

- Modelo base: `yolo11n.pt` (COCO), ajustado a 1 clase.
- PyTorch 2.15.0+cpu, Ultralytics 8.4.225, CPU Intel i5-12450HX.
- Pesos: `software/ai_training/runs/detect/robot_shoes/weights/best.pt`.
- Métricas y curvas: `software/ai_training/runs/detect/robot_shoes/`.

Resultado de la corrida (early stopping en época 16, mejor época 11):

| Métrica | Valor |
| :--- | ---: |
| Precisión (B) | 0.763 |
| Recall (B) | 0.757 |
| mAP50 | 0.784 |
| mAP50-95 | 0.436 |

Después se añadieron las fotos reales del usuario y se hizo un fine-tuning desde ese `best.pt`:

    .\.venv\Scripts\python.exe software\ai_training\training\train_indoor_yolo.py --data dataset_shoes\data.yaml --model software\ai_training\runs\detect\robot_shoes_fotos\weights\best.pt --epochs 6 --imgsz 384 --batch 16 --device cpu --workers 0 --patience 3 --lr0 0.0002 --freeze 0 --name robot_shoes_final

## 2.1 Fotos reales del usuario (`FOTOS/`)

`integrate_fotos.py` procesó las fotos del usuario en dos pasadas, deduplicando por hash para tolerar los renombrados:

- **4 fotos de zapatos de cuerpo completo** (`2.jpg`, `3.jpg`, `4.jpg`, `foto 1.jpg`, ya integradas) con **7 cajas revisadas manualmente**.
- **5 recortes de producto** (`zapatilla blanca/celeste/negra/plomo/roja.png`) con una caja por imagen; se añadieron en la segunda pasada.
- **9 fotos de aula/sillas** (`.jpeg`/`.png`, ahora renombradas `silla*.jpeg`) copiadas como **negativos duros** (etiqueta vacía) para que el detector no confunda patas de silla con zapatos. La carpeta se fue reorganizando durante la sesión; el dataset conserva las 9 versiones válidas integradas.
- Previews de control en `work/fotos_preview/`.

Las fotos de sillas también se pasaron por el detector COCO de sillas (`validate_chair_fotos.py` y `validate_fotos_pipeline.py`). En el último snapshot de la carpeta: **6/6 imágenes de aula con sillas detectadas** y 19 cajas de silla en total. Esa validación respalda el uso de `--chairs` en la demo; el ToF sigue siendo la fuente principal para obstáculos bajos.

## 2.2 Modelo final listo para probar

Fine-tuning de 6 épocas (mejor época 5) sobre el dataset final con `FOTOS/`:

| Métrica (val 84 imágenes) | Valor |
| :--- | ---: |
| Precisión (B) | 0.813 |
| Recall (B) | 0.778 |
| mAP50 | 0.805 |
| mAP50-95 | 0.446 |

Artefactos estables:

- PyTorch: `software/ai_training/models/robot_shoes_best.pt` (5.5 MB).
- NCNN 320: `software/ai_training/models/robot_shoes_ncnn_model/` (verificado con detecciones en las fotos reales).
- Run completo: `software/ai_training/runs/detect/robot_shoes_final/` (curvas, matriz de confusión, `results.csv`).
- Comparativa de runs: `robot_shoes` (Fashionpedia, mAP50 0.784), `robot_shoes_fotos` (primera integración, 0.793) y `robot_shoes_final` (0.805).

Prueba rápida del modelo sobre las fotos reales:

    .\.venv\Scripts\python.exe software\ai_training\training\validate_fotos_pipeline.py --chairs
    .\.venv\Scripts\python.exe software\ai_training\training\robot_camera_tof_demo.py --source FOTOS --chairs --no-display --save work\demo_fotos

> El modelo detecta bien zapatos en escenas completas y en varias fotos de cerca. Los recortes de producto muy cerrados y con fondos distintos (por ejemplo `zapatilla negra.png`) siguen siendo difíciles: el caso de uso real es la cámara a ras de suelo, no fotografía de producto. Para mejorar esa precisión hay que capturar más imágenes reales con la cámara del robot.

`train_indoor_yolo.py` crea un YAML temporal con ruta absoluta para que Ultralytics encuentre las imágenes aunque el `data.yaml` sea portable y se ejecute desde otra carpeta.

## 3. Calibración de los sensores ToF

Los VL53L0X no se entrenan con YOLO: se calibran sus umbrales de distancia con muestras etiquetadas. El flujo real es:

    # En la Raspberry Pi / ESP32 conectado por USB, emitiendo JSON por serie:
    # {"izquierda": 42.1, "centro": 18.0, "derecha": 90.0}
    .\.venv\Scripts\python.exe software\ai_training\tof\tof_calibration.py collect --port COM5 --out work\tof_real.csv --keys

    # Pulsa L para espacio libre y O para obstáculo mientras mueves sillas/zapatos.
    .\.venv\Scripts\python.exe software\ai_training\tof\tof_calibration.py train --data work\tof_real.csv --out software\ai_training\tof\tof_model.json

Sin hardware se validó el pipeline con 6000 muestras sintéticas (4800 train / 1200 val):

    .\.venv\Scripts\python.exe software\ai_training\tof\tof_calibration.py simulate --out work\tof_synthetic.csv
    .\.venv\Scripts\python.exe software\ai_training\tof\tof_calibration.py train --data work\tof_synthetic.csv --out software\ai_training\tof\tof_model.json

En el conjunto de validación retenido: F1=0.979 (izq), 0.996 (centro), 0.988 (der), con recall ≥ 0.96. El JSON guarda `caution_cm`, `critical_cm`, filtro temporal y métricas separadas de train/val. **El JSON actual es sintético: recalíbralo con el robot real antes de competir.**

## 4. Demostración integrada cámara + YOLO + ToF

Con la cámara de la laptop (índices 0 y 1 detectados en este equipo):

    .\.venv\Scripts\python.exe software\ai_training\training\robot_camera_tof_demo.py --source 0

Con el robot por serie y guardando vídeo:

    .\.venv\Scripts\python.exe software\ai_training\training\robot_camera_tof_demo.py --source 0 --tof-port COM5 --save work\demo_robot.mp4

Sin pantalla, para pruebas automáticas sobre una carpeta de imágenes:

    .\.venv\Scripts\python.exe software\ai_training\training\robot_camera_tof_demo.py --source dataset_shoes\images\val --no-display --save work\demo_val --max-frames 50

`--save` es un vídeo cuando la fuente es cámara/vídeo, y una carpeta de JPG cuando la fuente es una imagen o carpeta de imágenes.

El programa muestra la acción segura (`AVANZAR`, `GIRAR_*`, `EVITAR_ZAPATO_*`, `DETENER_*`), las cajas de zapatos y las distancias ToF filtradas. La regla de seguridad da prioridad al ToF: un obstáculo a distancia crítica detiene el robot aunque YOLO no vea nada.

## 5. Exportar para Raspberry Pi

    .\.venv\Scripts\python.exe software\ai_training\training\03_optimize_export.py --weights software\ai_training\models\robot_shoes_best.pt --format ncnn --imgsz 320 --output-dir software\ai_training\models\robot_shoes_ncnn_model

Copia la carpeta `robot_shoes_ncnn_model` a la Raspberry Pi y apunta el runtime al nuevo modelo. Antes de mover motores, prueba primero con `robot_camera_tof_demo.py` y las ruedas levantadas.

## 6. Siguiente paso obligatorio antes de la competencia

1. Capturar 200–500 fotos reales con la cámara montada en el robot, a su altura e inclinación, con zapatos, sillas y distintos pisos.
2. Revisar/corregir las etiquetas (el autoetiquetado COCO no detecta zapatos).
3. Reentrenar con `dataset_indoor` (11 clases) o con un dataset específico `zapato/silla`.
4. Calibrar el ToF con obstáculos reales y verificar los valores de `critical_cm`.
5. Exportar NCNN y medir FPS en la Raspberry Pi antes de competir.
