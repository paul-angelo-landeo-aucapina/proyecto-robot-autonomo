# Módulo de IA, visión y simulación (`software/ai_training/`)

Este módulo reúne el pipeline de visión del robot (**cámara CSI/USB + YOLO + sensores VL53L0X**), la simulación física en **Gazebo Harmonic 8.11** con **ROS 2 Jazzy**, los algoritmos de aprendizaje por refuerzo (**DQN / PyTorch**) y las herramientas de exportación de políticas y modelos.

---

## 📌 Estado actual (2 de diciembre de 2026)

| Componente | Estado | Ruta |
| :--- | :--- | :--- |
| Detector de zapatos (1 clase) | Bootstrap funcional | `models/robot_shoes_best.pt` |
| Modelo NCNN 320 para Raspberry Pi | Exportado; falta medir FPS en la Pi | `models/robot_shoes_ncnn_model/` |
| Dataset de zapatos | 494 train / 84 val; 796 / 144 cajas | `../../dataset_shoes/` |
| Calibración ToF | Sintética; falta calibración real | `tof/tof_model.json` |
| Demo cámara + YOLO + ToF | Funcional; **no actúa motores** | `training/robot_camera_tof_demo.py` |
| Integración física | **Incompleta** (2 ToF reales vs 3 zonas de la demo) | Ver guía, sección 6.4 |
| Dataset multiclase | Generado (1091 train / 309 val); entrenamiento `robot_vision` en curso | `../../dataset_robot/` |
| Captura con cámara real | Flujo probado; métricas pendientes | `docs/GUIA_ENTRENAMIENTO_CAMARA_PROPIA.md` |

> El mAP del detector se mide en el split de Fashionpedia, no en la cámara del robot. El ToF está calibrado con datos sintéticos. Ninguna de esas métricas debe presentarse como rendimiento real de competencia.

---

## 📁 Estructura del directorio

```text
software/ai_training/
├── README.md                    <- Este índice
├── requirements.txt             <- Dependencias de RL (PyTorch, TensorBoard, NumPy, SciPy)
│
├── docs/
│   ├── GUIA_ENTRENAMIENTO_YOLO.md          <- Guía vigente: datos, entrenamiento, evaluación, ToF y fusión
│   ├── GUIA_ENTRENAMIENTO_CAMARA_PROPIA.md <- Captura, anotación e importación con la cámara real
│   ├── REPORTE_ENTRENAMIENTO_2026-12-02.md <- Reporte de la corrida ejecutada
│   ├── guia_instalacion_y_arquitectura.md  <- Instalación, Gazebo/ROS 2 y arquitectura interna
│   ├── guia_entrenamiento_ia.md            <- Metodología de RL y DQN
│   ├── comandos_guia_gazebo.md             <- Cheat sheet de Gazebo/ROS 2
│   └── guia_resolucion_problemas.md        <- Runbook "si ocurre X, corre Y"
│
├── training/
│   ├── train_indoor_yolo.py        <- Validación + entrenamiento YOLO (crea YAML temporal absoluto)
│   ├── build_shoe_dataset.py       <- Descarga Fashionpedia y crea el dataset de zapatos
│   ├── integrate_fotos.py          <- Integra FOTOS/ con deduplicación por hash
│   ├── capture_camera_frames.py    <- Captura frames con la cámara real
│   ├── annotate_camera_frames.py   <- Anotador de cajas 0–3
│   ├── import_camera_frames.py     <- Importa capturas anotadas a dataset_robot
│   ├── evaluate_robot_model.py     <- Métricas por clase y reporte legible
│   ├── autolabel_images.py         <- Pseudo-etiquetado COCO (no detecta zapatos)
│   ├── validate_fotos_pipeline.py  <- Smoke test zapatos/sillas sobre FOTOS/
│   ├── validate_chair_fotos.py     <- Validación COCO de sillas
│   ├── 03_optimize_export.py       <- Exporta .pt a NCNN/ONNX (borra el destino si existe)
│   ├── robot_camera_tof_demo.py    <- Fusión cámara + YOLO + ToF; no actúa motores
│   ├── rpi_zero2w_vision_node.py   <- Nodo de seguimiento de personas + ToF frontal/trasero + UART
│   ├── build_robot_dataset.py      <- Dataset 4 clases (person/shoe/backpack/chair)
│   ├── capture_camera_frames.py    <- Captura frames de la cámara real (Windows DirectShow)
│   ├── annotate_camera_frames.py   <- Anotador local de cajas YOLO
│   ├── import_camera_frames.py     <- Importa capturas anotadas a dataset_robot
│   ├── evaluate_robot_model.py     <- Métricas por clase y matriz de confusión
│   ├── train_point_to_point_rl.py  <- DQN punto a punto
│   ├── train_evasion_rl.py         <- Evasión reactiva ToF con ROS 2
│   └── ...                         <- Otros scripts de RL y control
│
├── tof/
│   ├── tof_calibration.py          <- Simulación, captura serie, ajuste de umbrales y replay
│   ├── tof_model.json              <- Modelo activo (caution/critical + filtro temporal)
│   └── README.md                   <- Contrato de datos, calibración y seguridad
│
├── models/
│   ├── robot_shoes_best.pt         <- Modelo PyTorch estable
│   ├── robot_shoes_ncnn_model/     <- NCNN 320 para Raspberry Pi
│   └── robot_diferencial.urdf.xacro<- Chasis 2WD, cámara CSI-2 y ToF de simulación
│
├── worlds/                         <- Escenarios SDF 1.8 (laberinto, rampa, piso plano)
├── launch/                         <- Launch files de ROS 2
├── policies/                       <- Políticas RL y header C++ para el ESP32
├── tools/                          <- Simulador visual y emisor de comandos
└── yolo/                           <- Versiones históricas de scripts (no usar como guía)
```

Los datasets viven fuera de este módulo: `dataset_shoes/`, `dataset_indoor/`, `dataset_robot/` y `FOTOS/` están en la raíz del repositorio.

---

## 🚀 Inicio rápido (Windows PowerShell)

Ejecuta desde la raíz del repositorio:

```powershell
# 1. Validar el dataset de zapatos
.\.venv\Scripts\python.exe software\ai_training\training\train_indoor_yolo.py `
  --data dataset_shoes\data.yaml --validate-only

# 2. Demo cámara + YOLO + ToF (sin motores)
.\.venv\Scripts\python.exe software\ai_training\training\robot_camera_tof_demo.py `
  --model software\ai_training\models\robot_shoes_best.pt --source 0 --chairs

# 3. ToF sintético (verifica el pipeline; no es calibración real)
.\.venv\Scripts\python.exe software\ai_training\tof\tof_calibration.py simulate --out work\tof_synthetic.csv
.\.venv\Scripts\python.exe software\ai_training\tof\tof_calibration.py train `
  --data work\tof_synthetic.csv --out software\ai_training\tof\tof_model.json

# 4. Exportar el modelo a NCNN (ruta nueva; no apuntar a una carpeta activa: se borra)
.\.venv\Scripts\python.exe software\ai_training\training\03_optimize_export.py `
  --weights software\ai_training\models\robot_shoes_best.pt `
  --format ncnn --imgsz 320 `
  --output-dir software\ai_training\models\robot_shoes_ncnn_model_320
```

En Linux/macOS, sustituye `.\.venv\Scripts\python.exe` por `.venv/bin/python` y las barras invertidas por `/`.

Simulación Gazebo (Linux o WSL2 con WSLg):

```bash
cd software/ai_training
gz sim -r worlds/laberinto_obstaculos.world
```

---

## 🧠 Pipeline de visión y reglas de seguridad

```text
Cámara CSI/USB
      │
      ▼
YOLO (zapatos; opcional COCO sillas/personas)
      │  cajas + confianza
      ▼
Fusión con ToF (VL53L0X)
      │  distancia + filtro temporal
      ▼
Acción segura: AVANZAR / GIRAR_* / EVITAR_* / DETENER_*
```

Prioridad de la fusión en `robot_camera_tof_demo.py`:

1. ToF en zona crítica → `DETENER_OBSTACULO` (aunque YOLO no vea nada).
2. Persona cercana → `DETENER_PERSONA`.
3. ToF en zona de precaución → maniobra ToF (`EVITAR_FRONTAL`, `GIRAR_*`).
4. Silla o mochila cercana → `EVITAR_OBSTACULO_*`.
5. Zapato cercano → `EVITAR_ZAPATO_*`.
6. Si no hay obstáculo → `AVANZAR`.

La demo **solo lee** el puerto serie del ToF y dibuja la decisión. No envía comandos a los motores ni sustituye al runtime de navegación.

---

## 📖 Documentación

- **[Guía de entrenamiento YOLO + ToF](docs/GUIA_ENTRENAMIENTO_YOLO.md)** — fuente de verdad para datos, entrenamiento, evaluación, calibración y fusión.
- **[Guía para entrenar con tu misma cámara](docs/GUIA_ENTRENAMIENTO_CAMARA_PROPIA.md)** — captura, anotación, importación y reentrenamiento.
- [Reporte de la corrida 2026-12-02](docs/REPORTE_ENTRENAMIENTO_2026-12-02.md) — resultados y limitaciones.
- [Calibración ToF](tof/README.md) — contrato de datos, umbrales y seguridad.
- [Dataset de zapatos](../../dataset_shoes/README.md) — composición, procedencia y regeneración.
- [Dataset multiclase](../../dataset_robot/README.md) — composición, procedencia y regeneración.
- [FOTOS](../../FOTOS/README.md) — material crudo y estado de integración.
- [Instalación y arquitectura](docs/guia_instalacion_y_arquitectura.md) — Gazebo, ROS 2 y simulación.
- [Metodología de RL](docs/guia_entrenamiento_ia.md) — DQN y entrenamiento online.
- [Runbook de problemas](docs/guia_resolucion_problemas.md) — diagnóstico rápido.

---

## 🧭 Reglas de trabajo

1. **Rutas portables:** no escribas rutas absolutas de usuario en scripts ni documentos versionados. Usa rutas relativas a la raíz del repositorio.
2. **Un solo dataset de evaluación:** no compares mAP entre splits distintos ni evalúes con imágenes usadas en entrenamiento.
3. **Etiquetas revisadas:** el autoetiquetado COCO no detecta zapatos y puede confundir manos/piernas con personas. Revisa siempre.
4. **Sin fuga de datos:** separa train/val por escena o producto; deduplica por hash.
5. **Seguridad primero:** prueba con las ruedas levantadas y la parada de emergencia accesible. No muevas motores con umbrales ToF sin calibrar.
6. **Runs fuera de Git:** `runs/`, pesos grandes y logs se regeneran con los comandos documentados.
