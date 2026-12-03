# Reporte de ejecución — YOLO zapatos + obstáculos ToF

**Fecha:** 2 de diciembre de 2026
**Equipo:** Windows 11, Intel Core i5-12450HX, 24 GB RAM, sin CUDA (CPU)
**Entorno:** Python 3.13.9, PyTorch 2.15.0+cpu, Ultralytics 8.4.225, OpenCV 5.1.0, PyYAML 6.0.4

## 1. Resultado

Se entrenó, validó y exportó un detector YOLO de zapatos, se calibró un modelo de obstáculos ToF y se dejó una demo integrada cámara + YOLO + ToF funcionando en Windows.

| Entregable | Ruta |
| :--- | :--- |
| Modelo PyTorch final | `software/ai_training/models/robot_shoes_best.pt` |
| Modelo NCNN 320 (Raspberry Pi) | `software/ai_training/models/robot_shoes_ncnn_model/` |
| Dataset YOLO | `dataset_shoes/` (494 train / 84 val; 796 / 144 cajas) |
| Modelo ToF | `software/ai_training/tof/tof_model.json` |
| Demo integrada | `software/ai_training/training/robot_camera_tof_demo.py` |
| Guía completa | `software/ai_training/docs/GUIA_ENTRENAMIENTO_YOLO.md` |

> **Alcance real:** el detector es un bootstrap entrenado principalmente con Fashionpedia. El ToF está calibrado con datos sintéticos. La demo no actúa motores. No es un sistema listo para competir sin las acciones de la sección 6.

## 2. Datos usados

- **Fashionpedia 4 categories** (CC BY 4.0, Hugging Face): 560 imágenes descargadas bajo demanda, 784 cajas de zapato. Split 476 train / 84 val.
- **`FOTOS/` del usuario:** se integraron 18 archivos en `dataset_shoes`: 9 fotos de zapatos con 12 cajas revisadas y 9 negativos duros (aula/sillas). La carpeta se reorganizó después; por contenido, solo 10 de los 47 archivos actuales están en el dataset (5 zapatos y 5 sillas).
- **Split final usado por el modelo:** 493 train / 84 val, 796 cajas en train. Después se añadió `silla curcuma.png` como negativo (`fotos_neg_silla_curcuma`), dejando 494 train para el próximo fine-tuning.
- **Validación:** 84 imágenes, 144 cajas, 9 fondos sin objeto. No contiene imágenes de `FOTOS/`.

## 3. Entrenamiento YOLO

Corrida inicial: `yolo11n.pt`, 20 épocas planeadas, early stopping en época 16 (mejor época 11), mAP50 = 0.784.

Fine-tuning con las fotos reales en dos etapas: `robot_shoes` → `robot_shoes_fotos` (10 épocas, `lr0=0.0004`) → `robot_shoes_final` (6 épocas, `lr0=0.0002`, mejor época 5):

| Métrica | Valor |
| :--- | ---: |
| Precisión (B) | 0.813 |
| Recall (B) | 0.778 |
| mAP50 | 0.805 |
| mAP50-95 | 0.446 |

- Salida completa: `software/ai_training/runs/detect/robot_shoes_final/`.
- Re-ejecución de `val` sobre el mismo split: `P=0.816, R=0.792, mAP50=0.803, mAP50-95=0.439`. La variación es normal por NMS/aumentos de validación.
- **Sesgo:** estas métricas se miden en Fashionpedia, no en la cámara del robot. No deben presentarse como precisión real en la competencia.
- **Experimento descartado:** `robot_shoes_hard` sobremuestreó 4 fotos difíciles 10×. El checkpoint seleccionado por fitness (época 3) validó `P=0.772, R=0.715, mAP50=0.739, mAP50-95=0.418`; ninguna época superó el mAP50=0.805 del modelo final. No se adoptó.

## 4. Calibración ToF

6000 muestras sintéticas (4800 train / 1200 val). Umbrales del JSON activo:

| Sensor | Caution | Critical | F1 val | Recall val | Precision val |
| :--- | ---: | ---: | ---: | ---: | ---: |
| Izquierda | 45.5 cm | 25.0 cm | 0.979 | 0.959 | 1.000 |
| Centro | 51.4 cm | 28.3 cm | 0.996 | 0.992 | 1.000 |
| Derecha | 46.5 cm | 25.6 cm | 0.988 | 0.977 | 1.000 |

- `caution_cm` se ajusta con el percentil 95 de las muestras positivas + 2 cm, más 2 cm de margen.
- `critical_cm` **no se aprende**: se deriva como `max(6, 0.55 × caution_cm)`.
- El filtro temporal usa ventana 5 y 3 lecturas consecutivas; `expire_seconds` está en el JSON pero la demo no lo usa.
- **Sesgo:** el simulador separa obstáculos (8–48 cm) de espacio libre (80–120 cm); un umbral intermedio acierta casi siempre. El F1 sintético no es evidencia de precisión real. Recalibrar con los VL53L0X reales usando `tof_calibration.py collect`.
- **Gap de integración:** el firmware actual expone 2 ToF (frontal/trasero o 2 frontales ±20°), mientras la demo y el JSON esperan 3 zonas (`izquierda`, `centro`, `derecha`). No es plug-and-play; ver la guía, sección 6.4.

## 5. Verificaciones ejecutadas

- `train_indoor_yolo.py --validate-only`: dataset de 494 train / 84 val válido.
- Exportación NCNN: `model.ncnn.param` y `model.ncnn.bin` presentes; `metadata.yaml` con `imgsz: [320, 320]` y clase `shoe`.
- `validate_fotos_pipeline.py --chairs` (snapshot del 2 dic, 11 imágenes: 5 zapatos + 6 aulas): 2/5 recortes de producto detectados a conf 0.25; 6/6 imágenes de aula con sillas, 19 cajas. Es un smoke test, no un benchmark: la carpeta `FOTOS/` cambió después y una imagen de aula produjo un falso positivo de zapato a 0.702.
- Demo con cámara real (índice 0): 30 fotogramas procesados, vídeo en `work/live_demo.mp4`; el ToF simulado disparó `DETENER_OBSTACULO`.
- Filtro temporal de la demo corregido: una lectura aislada en zona de precaución ya no dispara evasión; se exigen 3 lecturas consecutivas. La zona crítica sigue actuando de inmediato.
- Demo sobre silla real: `EVITAR_SILLA_GIRAR_DERECHA` con 1 silla detectada.
- `py_compile` correcto en los scripts nuevos.
- Revalidación del modelo final: `P=0.816, R=0.792, mAP50=0.803, mAP50-95=0.439`.

## 6. Limitaciones y siguientes pasos

1. **Cámara real:** capturar 200–500 fotos con la cámara montada en el robot (13.1 cm, ~10° hacia abajo), etiquetarlas manualmente y reentrenar. Fashionpedia no representa esa perspectiva. Flujo: [`GUIA_ENTRENAMIENTO_CAMARA_PROPIA.md`](GUIA_ENTRENAMIENTO_CAMARA_PROPIA.md).
2. **Test limpio:** reservar 50–100 fotos nuevas y reportar métricas solo sobre ese conjunto. No evaluar con `FOTOS/` ya usadas en entrenamiento.
3. **ToF real:** recalibrar con obstáculos y distancias reales; verificar `critical_cm` a la velocidad de operación. El JSON actual es sintético.
4. **Contrato de sensores:** unificar 2 vs 3 zonas y los umbrales del firmware (`180/80 mm`) con los del modelo (`~455–514 / ~250–283 mm`) antes de mover motores.
5. **Integración:** la demo no actúa motores. Para el robot real, integrar la fusión en `software/core_control/robot_runtime.py` o en el firmware; hoy el runtime detecta clases COCO de interior, no el modelo de zapatos.
6. **Rendimiento:** probar NCNN en la Pi Zero 2 W y medir FPS/latencia reales.
7. **Dataset multiclase:** `dataset_robot/` (person, shoe, backpack, chair) tiene 1091 train / 309 val y un entrenamiento `robot_vision` en curso; revisar cajas de marco completo y fugas train/val antes de usar sus métricas.
8. **Seguridad:** pruebas iniciales con ruedas levantadas, parada de emergencia accesible y velocidad limitada.
