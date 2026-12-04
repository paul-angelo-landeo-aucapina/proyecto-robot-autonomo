# ⚠️ `dataset_indoor` — etiquetas automáticas rechazadas

Las imágenes y etiquetas de este directorio se generaron con autoetiquetado COCO y **contienen errores graves**:

- Zapatos, manos y piernas fueron etiquetados como `person`.
- Mochilas fueron etiquetadas como `suitcase` o `person`.
- Las cajas son de imagen completa en varios casos.

**No uses este dataset para entrenar.** Se conserva solo como referencia histórica.

Usa el dataset limpio de 4 clases:

```
dataset_robot/
  0 person
  1 shoe
  2 backpack
  3 chair
```

Guía: [`../software/ai_training/docs/GUIA_ENTRENAMIENTO_CAMARA_PROPIA.md`](../software/ai_training/docs/GUIA_ENTRENAMIENTO_CAMARA_PROPIA.md)

Si quieres reutilizar estas imágenes, anótalas de nuevo con `annotate_camera_frames.py` o una herramienta como CVAT/Label Studio y luego impórtalas a `dataset_robot`.
