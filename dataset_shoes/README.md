# Dataset de zapatos (`dataset_shoes/`)

Dataset YOLO de **1 clase** (`shoe`) creado para el detector de zapatos del robot.

## Contenido verificado (2 dic 2026)

| Split | Imágenes | Cajas | Composición |
| :--- | ---: | ---: | :--- |
| `train` | 494 | 796 | 476 Fashionpedia (405 con 784 cajas + 71 fondos) + 18 derivadas de `FOTOS/` (9 zapatos con 12 cajas + 9 negativos) |
| `val` | 84 | 144 | 84 Fashionpedia (75 con cajas + 9 fondos) |
| **Total** | **578** | **940** | Sin imágenes de `FOTOS/` en validación |

- `images/train`, `images/val`: imágenes JPG.
- `labels/train`, `labels/val`: etiquetas YOLO (`clase xc yc ancho alto`, normalizadas).
- `data.yaml`: `nc: 1`, `names: {0: shoe}` y ruta portable (`path: .`).

> El modelo `robot_shoes_final` se entrenó con 493 imágenes de train. Después se añadió `silla curcuma.png` como negativo (`fotos_neg_silla_curcuma`), dejando 494 para el próximo fine-tuning. Las 796 cajas de train incluyen las 12 cajas manuales de las fotos de zapatos de `FOTOS/`.

## Origen y licencia

- **Fashionpedia 4 categories** (`detection-datasets/fashionpedia_4_categories`, Hugging Face), licencia **CC BY 4.0**. Se descargaron solo las filas usadas mediante el datasets-server.
- **`FOTOS/` del usuario:** se integraron 18 archivos: 9 fotos de zapatos con cajas revisadas manualmente (4 de cuerpo completo + 5 recortes de producto) y 9 negativos duros (aula/sillas). `integrate_fotos.py` deduplica por hash para tolerar renombrados.
- La carpeta `FOTOS/` se reorganizó después. Por contenido, solo 10 de sus 47 archivos actuales están en este dataset: 5 zapatos y 5 sillas usadas como negativos. Los otros 37 no están en `dataset_shoes`; 36 se incorporaron a `dataset_robot` (`ruedas de sillas` no se usa). Ver [`../dataset_robot/README.md`](../dataset_robot/README.md).

## Regenerar

Desde la raíz del repositorio:

```powershell
# 1. Descargar de nuevo las imágenes públicas (560)
.\.venv\Scripts\python.exe software\ai_training\training\build_shoe_dataset.py --max-shoes 480 --max-background 80 --workers 16

# 2. Validar antes de entrenar
.\.venv\Scripts\python.exe software\ai_training\training\train_indoor_yolo.py --data dataset_shoes\data.yaml --validate-only
```

> **No reejecutes `integrate_fotos.py` sin revisar las cajas.** El script asigna una caja de marco completo a cualquier archivo que empiece por `zapat*` si no tiene caja manual. Eso es aceptable para un recorte de producto aislado, pero incorrecto para una foto de cuerpo completo o una escena. Añade las cajas en `SHOE_BOXES` o revisa cada etiqueta antes de entrenar.

> No edites `data.yaml` con rutas absolutas: `train_indoor_yolo.py` genera un YAML temporal con la ruta resuelta para que Ultralytics lo encuentre desde cualquier directorio.

## Limitaciones y evaluación

- Fashionpedia son fotos de moda, no la perspectiva baja de la cámara del robot. Este dataset sirve como **bootstrap verificable**; para producción hay que capturar 200–500 fotos reales con la cámara montada en el robot, revisar etiquetas y reentrenar.
- El split de validación es solo Fashionpedia. **No uses `FOTOS/` como test** si sus imágenes se usaron en entrenamiento: las métricas serían optimistas.
- Para medir generalización real, reserva 50–100 fotos nuevas de la cámara del robot y no las uses en train ni val.
- Evita duplicados y variantes casi idénticas del mismo zapato entre train y val.
- El mAP50 de 0.805 del modelo actual se midió en este split de Fashionpedia; no es precisión en la competencia.

Ver la guía completa: [`../software/ai_training/docs/GUIA_ENTRENAMIENTO_YOLO.md`](../software/ai_training/docs/GUIA_ENTRENAMIENTO_YOLO.md).
