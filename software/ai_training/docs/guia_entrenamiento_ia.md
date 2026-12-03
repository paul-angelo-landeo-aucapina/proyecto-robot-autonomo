# Guía de Entrenamiento de Inteligencia Artificial y Aprendizaje por Refuerzo

Esta guía detalla el flujo de trabajo para entrenar las políticas de control del robot autónomo diferencial, tanto en simulador local como en Gazebo Harmonic.

---

## 1. Arquitectura de las Políticas de Control

El robot cuenta con dos mecanismos de toma de decisiones:
1. **Control Reactivo Milimétrico**: reglas deterministas del firmware para evasión rápida ante obstáculos a $<180\text{ mm}$ (zona de frenado) y $<80\text{ mm}$ (parada activa y retroceso durante 250 ms con TB6612FNG).
2. **Navegación Estabilizada (Heading Hold / DQN)**: redes neuronales y control PI asistido por sensor inercial MPU6050 para evitar derivas angulares y corregir rumbo en rampas con pendiente de $12.7^\circ$.

> **No confundas estos umbrales con los del modelo ToF de visión.** `tof/tof_model.json` usa `caution_cm ≈ 45–51 cm` y `critical_cm ≈ 25–28 cm` (calibración sintética). El firmware usa 180/80 mm. Son sistemas distintos; unifícalos antes de integrar la visión con los motores. Ver [`GUIA_ENTRENAMIENTO_YOLO.md`](GUIA_ENTRENAMIENTO_YOLO.md), sección 6.

---

## 2. Modalidad A: Entrenamiento DQN con PyTorch y CUDA (Punto a Punto)

Utiliza la red neuronal Deep Q-Network definida en [`train_point_to_point_rl.py`](../training/train_point_to_point_rl.py). Corre acelerada por GPU sobre el entorno virtual local.

### Comandos de Ejecución

1. **Activar el entorno virtual**:
   - En Linux:
     ```bash
     source .venv/bin/activate
     ```
   - En Windows:
     ```cmd
     .venv\Scripts\activate
     ```

2. **Lanzar el entrenamiento**:
   ```bash
   python software/ai_training/training/train_point_to_point_rl.py
   ```

3. **Monitoreo en vivo**:
   ```bash
   tensorboard --logdir software/ai_training/runs/
   ```
   Abrir `http://localhost:6006` en el navegador.

---

## 3. Modalidad B: Entrenamiento Online en Gazebo Sim con ROS 2

Utiliza el simulador de física ODE para interactuar con sensores simulados (2x ToF VL53L0X a 50 Hz y MPU6050 a 100 Hz). El URDF de simulación expone 2 ToF (`/distance/left`, `/distance/right`); la demo de visión usa 3 zonas (`izquierda`, `centro`, `derecha`) y el firmware real usa 2 (frontal/trasero o 2 frontales). No son el mismo contrato.

### Comandos de Ejecución

1. **Lanzar Gazebo en modo servidor Headless (ahorra 80% de recursos)**:
   - En Linux:
     ```bash
     gz sim -s -r software/ai_training/worlds/laberinto_obstaculos.world &
     ```
   - En Windows (PowerShell con Docker Desktop):
     ```powershell
     Start-Process docker -ArgumentList "run --rm --net=host -v ${PWD}:/workspace -w /workspace osrf/ros:jazzy-simulation gz sim -s -r software/ai_training/worlds/laberinto_obstaculos.world" -NoNewWindow
     ```

2. **Ejecutar el nodo de entrenamiento**:
   - En Linux (usando el wrapper de ROS 2):
     ```bash
     ros2-python software/ai_training/training/train_evasion_rl.py --episodes 1000 --timesteps 500
     ```
   - En Windows (PowerShell):
     ```powershell
     docker run --rm -it --net=host -v "${PWD}:/workspace" -w /workspace osrf/ros:jazzy-simulation python3 software/ai_training/training/train_evasion_rl.py --episodes 1000 --timesteps 500
     ```

3. **Finalizar simulación al concluir**:
   - En Linux:
     ```bash
     pkill -f "gz sim"
     ```
   - En Windows:
     ```powershell
     docker stop $(docker ps -q --filter ancestor=osrf/ros:jazzy-simulation)
     ```

---

## 4. Exportación y Despliegue al Microcontrolador ESP32

Una vez completado el entrenamiento:
1. El script genera las ganancias óptimas y la tabla de pesos en [`politica_entrenada_robot.json`](../policies/politica_entrenada_robot.json).
2. Se compila directamente en la cabecera C++ [`politica_optima_esp32.h`](../policies/politica_optima_esp32.h).
3. Este header contiene las ganancias de referencia para la configuración del firmware en [`firmware/`](../../firmware/).

---

## 5. Entrenamiento Completo para Raspberry Pi Zero 2 W (Salón 4×4 m)

1. **Entrenar política de navegación RL alineada a sensores reales** (ToF frontal `0°`, ToF trasero `180°`, IMU y 3 sectores de cámara `62.2°` FOV):
   ```bash
   source .venv/bin/activate
   python software/ai_training/training/train_salon_nav_rl.py --episodes 500
   ```
   Esto genera `software/ai_training/policies/nav_dqn_salon.pt` y la política liviana en NumPy `software/ai_training/policies/nav_dqn_salon.json` (<100 KB, sin PyTorch en la Pi Zero 2 W).

2. **Preparar el modelo de visión YOLO → NCNN (`256×256`):**
   - Instalar dependencias de visión/NCNN en `.venv` (conservando `torch` CUDA `cu132`):
     ```bash
     uv pip install --python .venv/bin/python --index-url https://download.pytorch.org/whl/cu132 --no-deps torchvision
     uv pip install --python .venv/bin/python ultralytics opencv-python pyyaml ncnn pnnx onnx onnxruntime pyserial
     ```
   - Ruta rápida: `yolo11n.pt` es un modelo **COCO de 80 clases**, no un modelo de 11 clases de interior. El runtime filtra las clases de interés (`person`, `chair`, `backpack`, etc.). Para un modelo propio de 11 clases hay que entrenarlo primero:
     ```bash
     python software/ai_training/training/03_optimize_export.py --weights yolo11n.pt --format ncnn --imgsz 256 --output-dir software/core_control/models/yolo11n_ncnn_model
     ```
     > `03_optimize_export.py` borra `--output-dir` si ya existe. No apuntes a una carpeta activa sin respaldo.
   - Ruta con fine-tuning desde altura de robot (autoetiquetado COCO; **revisar todas las etiquetas** antes de entrenar):
     ```bash
     python software/ai_training/training/01_dataset_collector.py --preset indoor --output-dir ./dataset_indoor
     python software/ai_training/training/02_train_yolo_person.py --data ./dataset_indoor/data.yaml --imgsz 256 --export-ncnn
     ```
     El autoetiquetado COCO no detecta zapatos y puede confundir manos/piernas con personas; `dataset_indoor` no es apto para entrenar sin revisión. Para el detector de zapatos usa `dataset_shoes` y `train_indoor_yolo.py` (ver [`GUIA_ENTRENAMIENTO_YOLO.md`](GUIA_ENTRENAMIENTO_YOLO.md)).

3. **Ejecución en Raspberry Pi Zero 2 W (modo híbrido con aprendizaje online de sillas y mesas):**
   ```bash
   python3 software/core_control/robot_runtime.py --map software/core_control/maps/salon_4x4.json --model software/core_control/models/yolo11n_ncnn_model --nav-mode hybrid --nav-policy software/ai_training/policies/nav_dqn_salon.json
   ```
