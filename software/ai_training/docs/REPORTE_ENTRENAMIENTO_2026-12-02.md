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
| Dataset YOLO | `dataset_shoes/` (493 imágenes usadas en el entrenamiento final / 84 val, 796 cajas; después se añadió 1 negativo nuevo) |
| Modelo ToF | `software/ai_training/tof/tof_model.json` |
| Demo integrada | `software/ai_training/training/robot_camera_tof_demo.py` |
| Guía completa | `software/ai_training/docs/GUIA_ENTRENAMIENTO_YOLO.md` |

## 2. Datos usados

- **Fashionpedia 4 categories** (CC BY 4.0, Hugging Face): 560 imágenes descargadas bajo demanda, 784 cajas de zapato.
- **`FOTOS/` del usuario:** 9 fotos de zapatos (4 de cuerpo completo + 5 recortes de producto) con cajas revisadas; 9 fotos de aula como negativos duros.
- **Split:** 493 train / 84 val para el modelo final. Con posterioridad se añadió `silla curcuma.png` como negativo (494 train) para el próximo fine-tuning.

## 3. Entrenamiento YOLO

Corrida inicial: `yolo11n.pt`, 20 épocas planeadas, early stopping en época 16 (mejor época 11), mAP50=0.784.

Fine-tuning con las fotos reales: 6 épocas desde el mejor checkpoint, mejor época 5:

| Métrica | Valor |
| :--- | ---: |
| Precisión (B) | 0.813 |
| Recall (B) | 0.778 |
| mAP50 | 0.805 |
| mAP50-95 | 0.446 |

Salida completa: `software/ai_training/runs/detect/robot_shoes_final/`.

## 4. Calibración ToF

6000 muestras sintéticas (4800 train / 1200 val). Umbrales aprendidos:

| Sensor | Caution | Critical | F1 val | Recall val |
| :--- | ---: | ---: | ---: | ---: |
| Izquierda | 45.5 cm | 25.0 cm | 0.979 | 0.959 |
| Centro | 51.4 cm | 28.3 cm | 0.996 | 0.992 |
| Derecha | 46.5 cm | 25.6 cm | 0.988 | 0.977 |

El JSON incluye filtro temporal (ventana 5, 3 lecturas consecutivas). **Es una calibración sintética**: debe repetirse con los VL53L0X reales usando `tof_calibration.py collect`.

## 5. Verificaciones ejecutadas

- `train_indoor_yolo.py --validate-only`: dataset de 493 train / 84 val válido.
- Exportación NCNN: `model.ncnn.param` y `model.ncnn.bin` presentes; inferencia NCNN carga la clase `shoe`.
- `validate_fotos_pipeline.py --chairs`: 2/5 recortes de producto detectados a conf 0.25; 6/6 imágenes de aula con sillas (19 cajas).
- Demo con cámara real (índice 0): 30 fotogramas procesados, vídeo en `work/live_demo.mp4`; ToF simulado disparó `DETENER_OBSTACULO` correctamente.
- Demo sobre silla real: `EVITAR_SILLA_GIRAR_DERECHA` con 1 silla detectada.
- `py_compile` correcto en todos los scripts nuevos.

## 6. Limitaciones y siguiente paso

1. Fashionpedia son fotos de moda; faltan imágenes reales a ras de suelo. Capturar 200–500 fotos con la cámara del robot y reentrenar.
2. Los recortes de producto muy cerrados siguen siendo difíciles; el caso de uso es la cámara del robot, no fotografía de producto.
3. Recalibrar el ToF con distancias reales y verificar `critical_cm` antes de mover motores.
4. Probar el modelo NCNN en la Raspberry Pi y medir FPS reales.
5. Las pruebas iniciales deben hacerse con las ruedas levantadas y la parada de emergencia accesible.
