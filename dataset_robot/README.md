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
- **Instancias train:** person 985, shoe 696, backpack 334, chair 401.
- **Instancias val:** person 357, shoe 148, backpack 41, chair 147.

Auditoría (`audit_robot_dataset.py`): **0 imágenes corruptas, 0 duplicados entre train/val, 64 fondos en train y 9 en val**. Hay 33 cajas muy pequeñas (<0,05 % del área) que se conservan porque pueden corresponder a objetos lejanos; si se busca máxima precisión, se pueden filtrar.

Para el entrenamiento se usa `--cls-pw 0.5`, que produjo pesos aproximados `[person 0.731, shoe 0.869, backpack 1.255, chair 1.145]` para compensar el desbalance.

Fuentes:

1. **Fashionpedia** (CC BY 4.0): 400 train / 84 val con anotaciones de zapato, reutilizadas de `dataset_shoes`.
2. **COCO 2017** (CC BY 4.0): subconjunto de imágenes con `person`, `backpack` y `chair`, descargadas bajo demanda en `work/coco/`.
3. **`FOTOS/` del usuario:** 46 imágenes integradas (23 de zapatos/pies, 5 mochilas, 7 sillas, 1 piernas, 10 manos como negativos duros), con cajas ajustadas o marco completo según el caso.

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

## Regenerar

Requiere `work/coco/annotations/instances_{train,val}2017.json`:

```powershell
.\.venv\Scripts\python.exe software\ai_training\training\build_robot_dataset.py --coco-train 650 --coco-val 220 --fashion-train 400 --workers 24
```

El script:

- Limpia y reconstruye el dataset.
- Deduplica por hash.
- Filtra cajas COCO muy ocluidas (`area/bbox`) para reducir ruido.
- Separa por origen (Fashionpedia/COCO train/val) y deduplica por hash. **Riesgo pendiente:** las variantes casi idénticas de `FOTOS/` pueden quedar repartidas entre train y val; revisa ese caso antes de reportar métricas.
- Usa `image_utils.py` para rutas Windows con tildes/ñ.

## Añadir imágenes de tu cámara

Ver [`../software/ai_training/docs/GUIA_ENTRENAMIENTO_CAMARA_PROPIA.md`](../software/ai_training/docs/GUIA_ENTRENAMIENTO_CAMARA_PROPIA.md).

## Limitaciones

- Fashionpedia son fotos de moda; el dominio no es idéntico al suelo del aula.
- COCO contiene cajas ambiguas/ocluidas; se filtraron las más graves, pero no es un dataset perfecto.
- La mejor precisión se obtiene capturando y anotando imágenes reales con la cámara del robot.
- Ningún dataset garantiza ausencia total de sesgos; revisa siempre falsos positivos/negativos por clase.
