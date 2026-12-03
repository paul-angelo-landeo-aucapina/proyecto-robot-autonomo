# Guía Maestra de Entrenamiento e Integración de YOLO y Cámara en Linux

> **Documento histórico (seguimiento de personas).** La guía vigente para el detector de zapatos + ToF es [`../docs/GUIA_ENTRENAMIENTO_YOLO.md`](../docs/GUIA_ENTRENAMIENTO_YOLO.md). Este texto se conserva como referencia del pipeline de personas; sus rutas y métricas no aplican al modelo actual de zapatos.

**Proyecto:** Robot Móvil Autónomo Diferencial con Detección y Seguimiento de Personas  
**Fecha de Entrega:** Martes 17 de Noviembre  
**Rol:** Entrenador Técnico y Líder de Ingeniería en Robótica  

---

## 1. Arquitectura del Sistema: Subsumption Architecture (Brooks)

Un error común en proyectos estudiantiles es intentar ejecutar redes neuronales pesadas directamente en microcontroladores como el ESP32 o, en el otro extremo, confiarle la seguridad motriz crítica a un script de Python.

En nuestro diseño implementamos una **Arquitectura de Subsunción en 2 Niveles**, utilizada en robótica móvil profesional:

```
+-------------------------------------------------------------------------------+
|                       NIVEL SUPERIOR: CÓMPUTO IA (LINUX)                      |
|                                                                               |
|  [Cámara USB / CSI / IP] ---> [Hilo Desacoplado OpenCV (Zero-Buffer)]         |
|                                         |                                     |
|                                         v                                     |
|                                [Inferencia YOLOv8n]                           |
|                                 (Detección Personas)                          |
|                                         |                                     |
|                                         v                                     |
|                           [Visual Servoing PD Controller]                     |
|                         (Calcula e_x angular y e_z distancia)                 |
+----------------------------------------+--------------------------------------+
                                         | Trama Serial ($YOLO,PWM,STEER,DET)
                                         v
+-------------------------------------------------------------------------------+
|                 NIVEL INFERIOR: CONTROL EN TIEMPO REAL (ESP32)                |
|                                                                               |
|  [MPU6050 Gyro Z (100 Hz)] ---> Compensación Inercial de Trayectoria (PI)     |
|                                                                               |
|  [2x ToF VL53L0X] -------------> CAPA SUPREMA DE SEGURIDAD (REFLEJOS)         |
|                                  - < 180 mm: Frenado reactivo y evasión       |
|                                  - < 80 mm:  Parada de emergencia y retroceso |
|                                                                               |
|  [Driver TB6612FNG] -----------> PWM Hardware @ 20 kHz a Motores TT           |
+-------------------------------------------------------------------------------+
```

---

## 2. Cronograma de Acción de 48 Horas (Plan Martes 17)

| Día | Franja Horaria | Hito Clave de Entrega |
| :--- | :--- | :--- |
| **Domingo 15** | Tarde / Noche | 1. Instalar entorno en Linux (`requirements.txt`).<br>2. Probar cámara en vivo y telemetría serie con `04_yolo_camera_robot_tracker.py` usando `yolov8n.pt`. |
| **Lunes 16** | Mañana | 1. Grabar 3-5 minutos de dataset con `01_dataset_collector.py` colocando el robot a ras de suelo.<br>2. Ejecutar Transfer Learning acelerado con `02_train_yolo_person.py` (30 épocas, ~15 min). |
| **Lunes 16** | Tarde | 1. Optimizar e inferir a 30+ FPS (`03_optimize_export.py`).<br>2. Cargar firmware `esp32_firmware_yolo.ino` al ESP32 y calibrar ganancias PD de persecución. |
| **Martes 17** | Mañana | 1. Ensayos de validación con obstáculos frente a personas.<br>2. Generación de capturas de pantalla del HUD y gráficas de mAP@50 para la presentación. |

---

## 3. Instalación y Configuración del Entorno Linux

Abre una terminal en tu sistema Linux (Ubuntu 20.04 / 22.04 / 24.04, Debian o Raspberry Pi OS):

```bash
# 1. Navegar al directorio de YOLO del proyecto
cd "d:/PROYECTO DE ROBÓTICA/YOLO"  # O la ruta equivalente en tu Linux: ~/PROYECTO_ROBOTICA/YOLO

# 2. Asignar permisos a la camara y al puerto USB serial
sudo usermod -aG dialout,video $USER

# 3. Crear entorno virtual (Recomendado)
python3 -m venv venv_robot
source venv_robot/bin/activate

# 4. Instalar librerias requeridas
pip install --upgrade pip
pip install -r requirements.txt
```

---

## 4. Guía de Ejecución de los Módulos

### Módulo 1: Recolección y Auto-Etiquetado del Dataset
La cámara del robot está a solo **10-15 cm de altura**, lo que genera un ángulo de visión rasante (donde se ven pies, piernas y cuerpo en perspectiva empinada). 
Para no perder horas etiquetando a mano:
```bash
python3 01_dataset_collector.py --source 0 --auto-label --interval 0.5
```
* **Controles:**
  * Presiona `a` para activar la captura automática cada medio segundo mientras caminas frente al robot.
  * Presiona `s` para capturas manuales específicas (ej. personas sentadas o parcialmente tapadas).
  * Presiona `q` para terminar. Generará automáticamente `dataset_personas/data.yaml`.

---

### Módulo 2: Entrenamiento Rápido y Optimización de YOLO
Aplica Transfer Learning sobre YOLOv8 Nano congelando las capas iniciales (Backbone) para enfocar el aprendizaje en las características de la perspectiva del robot:
```bash
# En GPU NVIDIA:
python3 02_train_yolo_person.py --data ./dataset_personas/data.yaml --epochs 30 --batch 16 --imgsz 416

# En CPU Linux / Laptop:
python3 02_train_yolo_person.py --data ./dataset_personas/data.yaml --epochs 20 --batch 8 --imgsz 320 --device cpu
```

---

### Módulo 3: Exportación Acelerada para Inferencia en Tiempo Real
Convierte los pesos entrenados a formatos de inferencia que duplican la tasa de cuadros por segundo:
```bash
# Para Linux general / PC / Raspberry Pi:
python3 03_optimize_export.py --weights ./entrenamiento_yolo_robot/detector_personas_robot/weights/best.pt --format onnx --half
```

---

### Módulo 4: Ejecución del Algoritmo de Seguimiento en Tiempo Real
Conecta el ESP32 por USB y la cámara web, y lanza el tracker:
```bash
# Con puerto serie conectado al ESP32:
python3 04_yolo_camera_robot_tracker.py --source 0 --weights ./entrenamiento_yolo_robot/detector_personas_robot/weights/best.pt --port /dev/ttyUSB0

# Modo de prueba visual (sin robot fisico):
python3 04_yolo_camera_robot_tracker.py --source 0 --no-serial
```

---

## 5. Protocolo de Comunicación Serial (Linux <--> ESP32)

La comunicación bidireccional opera a **115200 baudios**:

### A. Trama enviada por Linux hacia el ESP32:
Formato: `$YOLO,<linear_pwm>,<steer_offset>,<target_detected>\n`
- `linear_pwm`: Entero entre `0` y `220` (Velocidad de avance proporcional a la distancia).
- `steer_offset`: Entero entre `-100` (giro máximo izquierda) y `+100` (giro máximo derecha).
- `target_detected`: `1` si hay persona en cuadro, `0` si el objetivo se perdió.

### B. Trama de Telemetría emitida por el ESP32 hacia Linux:
Formato: `$TELEM,<millis>,<estado>,<yaw>,<omega_z>,<dist_izq>,<dist_der>,<pwm_l>,<pwm_r>,<yolo_active>\n`

---

## 6. Argumentos de Defensa Técnica para el Jurado / Profesor

Si el jurado pregunta:

1. **¿Por qué no ejecutaron YOLO directamente dentro del microcontrolador ESP32?**  
   * *Respuesta de Ingeniero:* "El ESP32 opera a 240 MHz con 520 KB de SRAM, lo cual es óptimo para el bucle inercial a 100 Hz y la generación PWM por hardware a 20 kHz. Un modelo de visión convolucional como YOLO requiere millones de operaciones MAC en coma flotante por segundo. Por tanto, aplicamos una arquitectura distribuida: el cómputo de visión corre en el host Linux, mientras que el ESP32 garantiza la seguridad determinística en tiempo real."

2. **¿Qué sucede si el script de Python o la cámara se congelan mientras el robot avanza?**  
   * *Respuesta de Ingeniero:* "El ESP32 cuenta con un **Watchdog de Comunicación de 800 ms**. Si no recibe una trama `$YOLO` válida en ese lapso, detiene los motores de inmediato. Además, los sensores ToF VL53L0X tienen prioridad por hardware: si detectan un obstáculo a menos de 180 mm o 80 mm, el ESP32 ejecuta frenado activo y retroceso independientemente de lo que ordene la cámara."

3. **¿Cómo se estima la distancia a la persona con una sola cámara (visión monocular)?**  
   * *Respuesta de Ingeniero:* "Utilizamos la relación geométrica de perspectiva: la altura en píxeles del bounding box de una persona es inversamente proporcional a su distancia en el plano de tierra ($h_{box} \propto \frac{f \cdot H_{real}}{Z}$). Calibramos la altura deseada al 60% del alto de la imagen para mantener una distancia de seguridad de ~1.2 metros."
