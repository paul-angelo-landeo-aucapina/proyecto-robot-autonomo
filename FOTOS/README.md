# `FOTOS/` — material crudo para visión

Carpeta de imágenes aportadas por el usuario. **No es un dataset YOLO**: no contiene etiquetas y no debe usarse como conjunto de validación si sus imágenes se usaron en entrenamiento.

## Estado actual (2 dic 2026)

47 archivos de imagen:

| Categoría | Archivos | Uso |
| :--- | ---: | :--- |
| Zapatos (`zapat*`, `pies con zapatos`, `zapatos calzados`) | 23 | `shoe` en `dataset_robot`; recortes de producto + escenas |
| Mochilas (`mochila*`) | 5 | `backpack` en `dataset_robot` |
| Sillas (`silla*`, `sillas*`) | 7 | `chair` en `dataset_robot` (cajas COCO revisadas) |
| Manos (`manos*`) | 10 | Negativos duros para evitar falsos positivos |
| Piernas (`piernas*`) | 1 | Contexto de persona parcial |
| Otros (`ruedas de sillas`) | 1 | No usado; contexto de silla |

La integración actual está en `dataset_robot` (4 clases). El pipeline anterior `dataset_shoes` se conserva para comparativas. La comprobación se hizo por contenido (SHA-256), no por nombre, porque la carpeta se reorganizó varias veces.

## Reglas para usarlas

1. **Etiquetar manualmente** zapatos, mochilas y sillas. El autoetiquetado COCO no detecta zapatos y puede confundir manos/piernas con personas.
2. **No usar marcos completos** como caja de un zapato en una escena. La caja debe cubrir el objeto; el marco completo solo vale para un recorte de producto aislado.
3. **Separar por escena/producto:** no pongas variantes casi idénticas (p. ej. `zapatilla blanca` y `zapatilla blancoazul`) en train y val.
4. **No usar estas imágenes como test** si ya están en train. Para evaluar, captura fotos nuevas con la cámara del robot.
5. **Manos y piernas** son negativos duros / contexto: entrenan al detector a no disparar con piel o personas parciales.
6. **Nombres:** usa nombres descriptivos. El código soporta rutas con acentos y espacios mediante `image_utils.py`, pero los nombres ASCII simplifican la reproducibilidad.

## Cómo integrarlas

- Dataset multiclase: `software/ai_training/training/build_robot_dataset.py` (clases `person`, `shoe`, `backpack`, `chair`). Revisa las cajas y la separación train/val.
- Captura de la cámara real: `software/ai_training/training/capture_camera_frames.py`.
- Anotación: `software/ai_training/training/annotate_camera_frames.py`.

Ver también: [`../dataset_robot/README.md`](../dataset_robot/README.md), [`../dataset_shoes/README.md`](../dataset_shoes/README.md) y la guía [`../software/ai_training/docs/GUIA_ENTRENAMIENTO_CAMARA_PROPIA.md`](../software/ai_training/docs/GUIA_ENTRENAMIENTO_CAMARA_PROPIA.md).
