# Archivo Histórico — Visión Raspberry Pi Zero 2 W (`archive/rpi_vision/`)

Este directorio agrupa los datasets de cámara, fotos de validación y modelos YOLO/NCNN pensados originalmente para la **Raspberry Pi Zero 2 W** (descartada por falla física en su conector de cámara).

La arquitectura activa de percepción y evasión en tiempo real ahora corre con **TinyML sobre `ESP32-S3-DevKitC-1`** usando los sensores ToF `VL53L0X` + ruta desde teléfono en [`software/ai_training/tinyml_esp32s3/`](../../software/ai_training/tinyml_esp32s3/).

## Contenido Archivado
- `dataset_indoor/`, `dataset_robot/`, `dataset_shoes/`, `FOTOS/`: Datasets y capturas de cámara indoor/zapatos/sillas.
- `models/`: Pesos base `yolo11n.pt` y exportación `yolo11n_ncnn_model/`.
- `work/`: Scripts auxiliares de grilla y muestras de cámara (`make_grid.py`, `make_hard_dataset.py`, demos).
- `local_ignored/` *(ignorado en Git)*: Entrenamientos pesados locales (`datasets/`, `entrenamiento_yolo_robot/`, `runs/`, `weights/`, `yolo11l.pt`, `yolov8s-worldv2.pt`).
