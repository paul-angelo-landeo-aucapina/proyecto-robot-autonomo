# Ecosistema de Software — Proyecto Robot Autónomo

Este directorio organiza el firmware embebido en tiempo real (`ESP32-S3-DevKitC-1`), el entorno de entrenamiento de Inteligencia Artificial en el borde (Edge AI) y la simulación física del **Proyecto Robot Autónomo (`proyecto-robot-autonomo`)**.

---

## 1. Arquitectura de Software en Capas

El software del robot móvil opera bajo una estructura desacoplada en cuatro niveles jerárquicos:

```mermaid
graph TD
    subgraph L4 ["Capa de Simulación, Entrenamiento y Diagnóstico"]
        D1["Monitor Serial USB / Telemetría 115200 baudios"]
        D2["Visualizador TensorBoard (Curvas DQN)"]
        D3["Simulador Visual 2D Autónomo (tools/simulador_visual_windows.py)"]
    end

    subgraph L3 ["Capa de Simulación Física 3D y Visualización Local"]
        C1["Dual OLED SSD1306 en Bus I2C1 (DisplayManager a 8 Hz)"]
        C2["Captura de Audio I2S INMP441 (AudioManager DMA)"]
        C3["Simulador Físico Gazebo Harmonic 8.11 (gz-sim)"]
        C4["Nodos y Puentes de Transporte ROS 2 Jazzy"]
    end

    subgraph L2 ["Capa de Inteligencia y Percepción (50 Hz)"]
        B1["Estabilización de Rumbo (Heading Hold PI con MPU6050 en I2C0)"]
        B2["Evasión Reactiva Frontal (2x ToF VL53L0X en I2C0, umbrales 180 mm / 80 mm)"]
        B3["Agente Deep Q-Network (PyTorch con Aceleración CUDA)"]
    end

    subgraph L1 ["Capa de Control Embebido de Bajo Nivel"]
        A1["Control Diferencial PWM LEDC 20 kHz (Driver TB6612FNG)"]
        A2["Parada Activa (Short-Brake) y Retroceso de 250 ms"]
        A3["Lectura Analógica de Batería 2S (VBAT ADC1_CH0)"]
    end

    L4 <--> L3
    L3 <--> L2
    L2 <--> L1
```

---

## 2. Avances Implementados y Estado del Arte

### A. Firmware Modular para `ESP32-S3-DevKitC-1` (`software/firmware/`)
- **Separación de Buses I2C (`I2C0` + `I2C1`)**: Los sensores críticos de control (`MPU6050` en `0x68` + `2x VL53L0X` en `0x30`/`0x29`) corren a $400\text{ kHz}$ en `I2C0` (`GPIO 8/9`), mientras que las dos pantallas OLED `SSD1306` corren aisladas en `I2C1` (`GPIO 12/13`) refrescadas a $8\text{ Hz}$ por [`DisplayManager`](firmware/include/display_manager.h) sin bloquear el lazo determinista de $50\text{ Hz}$.
- **Audio Digital I2S (`INMP441`)**: [`AudioManager`](firmware/include/audio_manager.h) muestrea el micrófono MEMS digital por DMA (`16 kHz` mono, `GPIO 4/5/6`) sin bloquear la máquina de estados de navegación.
- **Control de Rumbo Consistente (`REP-103`)**: [`NavigationController`](firmware/include/navigation_controller.h) unifica la convención de signo angular ($+Z$ antihorario / izquierda) entre el mantenimiento de rumbo en línea recta (`Heading Hold PI` con $K_p = 2.852, K_i = 0.384$) y los giros pivote de $\pm 90^\circ$.

### B. Simulación Física y Aprendizaje por Refuerzo (`software/ai_training/`)
- **Mundos SDF 1.8 (Gazebo Harmonic)**:
  - [`worlds/laberinto_obstaculos.world`](ai_training/worlds/laberinto_obstaculos.world): Recinto cerrado para validación reactiva ante obstáculos.
  - [`worlds/pista_rampa_y_plano.world`](ai_training/worlds/pista_rampa_y_plano.world): Pista con inclinación de $12.7^\circ$ para evaluar tracción y adherencia.
- **Modelo URDF Actualizado**: [`robot_diferencial.urdf.xacro`](ai_training/models/robot_diferencial.urdf.xacro) refleja las cotas del chasis MDF ($14.9 \times 10.0 / 15.0\text{ cm}$), PCB AJV ($9 \times 15\text{ cm}$), vía ($130\text{ mm}$), rueda loca frontal (batalla $68\text{ mm}$) y sensores ToF a $\pm 20^\circ$.
- **Exportación a C++**: Ganancias exportadas en [`politica_optima_esp32.h`](ai_training/policies/politica_optima_esp32.h) y alineadas en [`robot_config.h`](firmware/include/robot_config.h).

---

## 3. Organización de Subdirectorios

- **[`firmware/`](firmware/):** **[Activo]** Firmware C++17 dual-target (`[env:esp32-s3-devkitc-1]` para `AJV v2.0` con ToF frontal dual $\pm 20^\circ$ y `[env:esp32doit-devkit-v1]` para `AJV-PiZero v3.1` con ToF **Frontal $0^\circ$ + Trasero $180^\circ$**), con drivers `TB6612FNG`, `MPU6050`, `2x VL53L0X`, `SSD1306 OLED` (dual o único `0x3C`), `INMP441` y puente `UART2` con Raspberry Pi Zero 2 W.
- **[`ai_training/`](ai_training/):** **[Activo]** Simulación física, mundos SDF, modelo URDF actualizado, entrenamiento DQN PyTorch y simulador visual 2D. Consultar el [README de ai_training](ai_training/README.md).
- **`core_control/` y `simulation/`:** Marcadores de espacio reservados para futura expansión de nodos ROS 2 distribuidos.

---

## 4. Portabilidad y Reglas de Trabajo Colaborativo (Git Safe)

> [!IMPORTANT]
> **Prohibido usar rutas absolutas de usuario en commits o scripts**:
> Nunca incluyas rutas fijas como `/home/usuario/...` o `C:\Users\usuario\...` en archivos versionados por Git.

```bash
# Navegar de forma portable desde la raíz del repositorio:
cd software/ai_training
```

---

## 5. Instalación de Dependencias para Simulación y Entrenamiento

### A. Simulación Física y Robótica (Gazebo Harmonic + ROS 2 Jazzy)
- **Linux (Arch / Ubuntu) y Windows (WSL2)**:
  1. `sudo systemctl enable --now docker.socket`
  2. `docker pull osrf/ros:jazzy-simulation`

### B. Entorno de Inteligencia Artificial y RL (PyTorch con CUDA)
```bash
uv venv .venv --python 3.12
source .venv/bin/activate
pip install -r software/ai_training/requirements.txt
python -c "import torch; print('CUDA disponible:', torch.cuda.is_available())"
```

---

## 6. Cómo Funciona el Sistema en Detalle

1. **Cálculo de Física (ODE a 500 Hz)**: Gazebo simula tracción ($\mu = 1.5$), rampas de $12.7^\circ$ y contactos del robot diferencial de $0.50\text{ kg}$ sobre la plataforma MDF de $14.9\text{ cm}$.
2. **Percepción Dual ToF + IMU**:
   - `2x VL53L0X` a $50\text{ Hz}$ (`I2C0`, ángulos físicos $\pm 20^\circ$ en carcasa).
   - `MPU6050` ($\omega_z$, `I2C0`) para compensación de rumbo PI.
3. **Interfaz Local Dual OLED (`I2C1`) y Audio I2S**:
   - `OLED 1` (`0x3C`) muestra estado FSM, barras ToF L/R y rumbo.
   - `OLED 2` (`0x3D` o jumper `I2C0 0x3C`) muestra batería 2S y nivel RMS del micrófono `INMP441`.
4. **Capa de Seguridad Crítica**: Frenado activo y giro pivote a $<180\text{ mm}$; parada de emergencia y retroceso de $250\text{ ms}$ a $<80\text{ mm}$.

> 📘 Para ecuaciones cinemáticas y flujo detallado, consulta el **[Manual de Instalación y Arquitectura Interna](ai_training/docs/guia_instalacion_y_arquitectura.md)**.

---

## 7. Percepción YOLO + ToF (actualización 2 dic 2026)

Se ejecutó el entrenamiento del detector de zapatos y la calibración de obstáculos ToF en Windows:

| Componente | Archivo | Estado |
| :--- | :--- | :--- |
| Dataset zapatos | `dataset_shoes/` | 578 imágenes Fashionpedia + 9 fotos reales (`FOTOS/`) |
| Entrenamiento | `ai_training/training/train_indoor_yolo.py` | Ejecutado en CPU; modelo estable en `ai_training/models/robot_shoes_best.pt` y NCNN en `ai_training/models/robot_shoes_ncnn_model/` |
| Fotos del usuario | `ai_training/training/integrate_fotos.py` | 9 fotos de zapatos etiquetadas + 9 negativos de aula |
| Validación sillas | `ai_training/training/validate_fotos_pipeline.py` | 6/6 imágenes de aula con sillas (19 detecciones) |
| Calibración ToF | `ai_training/tof/tof_calibration.py` | Umbrales y filtro temporal en `tof_model.json` |
| Demo integrada | `ai_training/training/robot_camera_tof_demo.py` | Cámara + zapatos + sillas + ToF |

```powershell
.\.venv\Scripts\python.exe software\ai_training\training\robot_camera_tof_demo.py --source 0 --chairs
```

Detalle completo en [`ai_training/docs/GUIA_ENTRENAMIENTO_YOLO.md`](ai_training/docs/GUIA_ENTRENAMIENTO_YOLO.md). Los runs y pesos están excluidos de Git por tamaño; se regeneran con los comandos documentados.
