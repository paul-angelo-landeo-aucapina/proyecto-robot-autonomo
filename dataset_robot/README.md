# Dataset de visión del robot (`dataset_robot/`)

Dataset YOLO de **4 clases** para la cámara del robot:

| ID | Clase | Uso |
| ---: | :--- | :--- |
| 0 | `person` | Seguridad: detener o evitar personas |
| 1 | `shoe` | Evitar pisar zapatos |
| 2 | `backpack` | Objeto/obstáculo |
| 3 | `chair` | Silla/obstáculo |

## Contenido

- **Train:** 1091 imágenes.
- **Val:** 309 imágenes.
- **Instancias train:** person 803, shoe 696, backpack 312, chair 340.
- **Instancias val:** person 262, shoe 148, backpack 106, chair 120.

Fuentes:

1. **Fashionpedia** (CC BY 4.0): 400 train / 84 val con anotaciones de zapato, reutilizadas de `dataset_shoes`.
2. **COCO 2017** (CC BY 4.0): subconjunto de `train2017` con `person`, `backpack` y `chair`. Se descarga bajo demanda en `work/coco/`.
3. **`FOTOS/` del usuario:** 23 fotos de zapatos, 5 de mochilas, 7 de sillas, piernas y manos (negativos duros), con cajas revisadas/ajustadas.

El dataset **no usa** las etiquetas automáticas de `dataset_indoor`: esas etiquetas asignaban zapatos/manos/piernas a `person` y no son seguras.

## Estructura

```
dataset_robot/
├── data.yaml
├── images/train/  labels/train/
├── images/val/    labels/val/
├── user_preview/  (cajas de control de las fotos del usuario)
└── summary.json
```

## Auditoría

Ejecutar:

```powershell
.\.venv\Scripts\python.exe software\ai_training\training\audit_robot_dataset.py
```

Resultado de la última reconstrucción:

- 0 imágenes corruptas.
- 0 duplicados entre train/val.
- 64 fondos en train, 9 en val.
- 33 cajas diminutas en train, 4 en val (<0,05 % del área). Se conservan porque pueden ser objetos lejanos.

## Regenerar

Requiere `work/coco/annotations/instances_train2017.json`:

```powershell
.\.venv\Scripts\python.exe software\ai_training\training\build_robot_dataset.py --coco-train 650 --coco-val 220 --fashion-train 400 --workers 24
```

El script:

- Limpia y reconstruye el dataset (**guarda una copia de este README** si se edita antes de reconstruir).
- Deduplica por hash.
- Filtra cajas COCO pequeñas, muy ocluidas o con centro en el borde.
- Genera un val held-out de COCO `train2017`, separado por ID de imagen.
- Usa `image_utils.py` para rutas Windows con tildes/ñ.

## Añadir imágenes de tu cámara

Ver [`../software/ai_training/docs/GUIA_ENTRENAMIENTO_CAMARA_PROPIA.md`](../software/ai_training/docs/GUIA_ENTRENAMIENTO_CAMARA_PROPIA.md).

## Limitaciones

- Fashionpedia son fotos de moda; el dominio no es idéntico al suelo del aula.
- COCO contiene cajas ambiguas/ocluidas; se filtraron las más graves, pero no es un dataset perfecto.
- La mejor precisión se obtiene capturando y anotando imágenes reales con la cámara del robot.
- Ningún dataset garantiza ausencia total de sesgos; revisa siempre falsos positivos/negativos por clase.
