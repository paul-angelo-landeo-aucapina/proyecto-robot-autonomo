# Dataset de zapatos (`dataset_shoes/`)

Dataset YOLO de **1 clase** (`shoe`) creado para el detector de zapatos del robot.

## Contenido

| Split | Imágenes | Origen |
| :--- | ---: | :--- |
| `train` | 494 | 476 Fashionpedia + 9 fotos de zapatos de `FOTOS/` + 9 fotos de aula como negativos |
| `val` | 84 | Fashionpedia (sin mezclar con `FOTOS/`) |
| **Total** | **578** | **796 cajas de zapato** |

> El modelo `robot_shoes_final` se entrenó con 493 imágenes de train. Después se añadió `silla curcuma.png` como negativo adicional (494); entra en el próximo fine-tuning.

- `images/train`, `images/val`: imágenes JPG.
- `labels/train`, `labels/val`: etiquetas YOLO (`clase xc yc ancho alto`, normalizadas).
- `data.yaml`: `nc: 1`, `names: {0: shoe}` y ruta portable.

## Origen y licencia

- **Fashionpedia 4 categories** (`detection-datasets/fashionpedia_4_categories`, Hugging Face), licencia **CC BY 4.0**. Se descargaron solo las filas usadas mediante el datasets-server.
- **`FOTOS/`** del usuario: 4 imágenes de zapatos de cuerpo completo con cajas revisadas manualmente + 5 recortes de producto (`zapatilla *.png`) + 8 imágenes de aula (sillas/pupitres) usadas como **negativos duros** para que el modelo no confunda patas de silla con zapatos. `integrate_fotos.py` deduplica por hash para tolerar renombrados.

## Regenerar

Desde la raíz del repositorio:

```powershell
# 1. Descargar de nuevo las imágenes públicas (560)
.\.venv\Scripts\python.exe software\ai_training\training\build_shoe_dataset.py --max-shoes 480 --max-background 80 --workers 16

# 2. Añadir las fotos locales del usuario y sus etiquetas revisadas
.\.venv\Scripts\python.exe software\ai_training\training\integrate_fotos.py

# 3. Validar antes de entrenar
.\.venv\Scripts\python.exe software\ai_training\training\train_indoor_yolo.py --data dataset_shoes\data.yaml --validate-only
```

> No edites `data.yaml` con rutas absolutas: `train_indoor_yolo.py` genera un YAML temporal con la ruta resuelta para que Ultralytics lo encuentre desde cualquier directorio.

## Limitaciones

Fashionpedia son fotos de moda, no la perspectiva baja de la cámara del robot. Este dataset sirve como **bootstrap verificable**; para producción hay que capturar 200–500 fotos reales con la cámara montada en el robot, revisar etiquetas y reentrenar. Ver [`../software/ai_training/docs/GUIA_ENTRENAMIENTO_YOLO.md`](../software/ai_training/docs/GUIA_ENTRENAMIENTO_YOLO.md).
