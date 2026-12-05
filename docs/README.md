# Robot Móvil Autónomo con Estabilización Inercial, Dual OLED, Audio I2S y Evasión ToF

> **Cierre del proyecto:** Ver el informe técnico completo en [`INFORME_FINAL_PROYECTO.md`](INFORME_FINAL_PROYECTO.md) y su versión académica en formato IEEE ([`ieee/robot_movil_autonomo_ieee.tex`](ieee/robot_movil_autonomo_ieee.tex) / [`ieee/robot_movil_autonomo_ieee.pdf`](ieee/robot_movil_autonomo_ieee.pdf)).

---

## 1. Descripción del Proyecto

El proyecto consiste en el diseño, desarrollo e integración de una plataforma robótica móvil autónoma de configuración diferencial (**2WD + rueda loca frontal**) sobre chasis **MDF (`14.9 × 10.0 / 15.0 cm`)** y tarjeta portadora modular **AJV (`9.0 × 15.0 cm`)** diseñada en **KiCad**, orientada a la navegación en interiores.

### Objetivos Operativos y Funcionales
1. **Desplazamiento Rectilíneo Estabilizado (*Heading Hold*):** Los motores reductores TT amarillos ($1:48$) presentan asimetrías mecánicas. El robot utiliza el giróscopo del sensor inercial **MPU6050 (eje Z)** para corregir el PWM diferencial en tiempo real mediante un controlador Proporcional-Integral (PI) a $50\text{ Hz}$ sin requerir encoders de rueda.
2. **Percepción Frontal y Evasión Reactiva:** Mediante dos sensores de tiempo de vuelo **VL53L0X (ToF)** orientados a $\pm 20^\circ$, mide la distancia milimétrica hacia obstáculos frontales. Al ingresar en la zona de frenado ($< 180\text{ mm}$), frena y pivota $\pm 90^\circ$ hacia el lado con mayor espacio libre monitoreado por el giróscopo.
3. **Parada de Emergencia y Retroceso de Seguridad:** Ante un obstáculo crítico a menos de $80\text{ mm}$, ejecuta frenado activo por puente H (**TB6612FNG**), retrocede $250\text{ ms}$ y gira buscando una ruta despejada.
4. **Visualización Local Dual OLED y Captura Acústica I2S:** Incorpora **2 pantallas OLED SSD1306 I2C** (en bus dedicado `I2C1`) para mostrar estado de navegación, distancias ToF, rumbo, nivel de batería 2S y actividad acústica capturada por el micrófono **INMP441 (I2S)**.
5. **Telemetría Serial y Ecosistema IA:** El **ESP32-S3-DevKitC-1** emite diagnósticos por consola USB/Serial a $115200\text{ baudios}$ (cada $250\text{ ms}$) y conserva compatibilidad de políticas con el módulo de entrenamiento DQN en Python/Gazebo.

---

## 2. Componentes a Usar

### Lista de Materiales (BOM)

| Categoría | Componente y Especificación | Estado |
|---|---|:---:|
| **Cómputo** | `ESP32-S3-DevKitC-1` (44 pines, Dual Core 240 MHz, 3.3 V) | **En uso** |
| **Sensórica Inercial** | Módulo `MPU6050` GY-521 (6-DOF, bus `I2C0`) | **En uso** |
| **Percepción Óptica** | `2x VL53L0X` Láser ToF 940 nm (`0x30` y `0x29` vía `XSHUT`) | **En uso** |
| **Displays** | `2x OLED SSD1306` 0.96" 128×64 I2C (bus `I2C1` / selector `JP1-JP2`) | **En uso** |
| **Audio** | Módulo micrófono MEMS digital `INMP441` (bus I2S) | **En uso** |
| **Driver de Potencia** | Módulo `TB6612FNG` (Doble puente H MOSFET 1.2 A cont.) | **En uso** |
| **PCB Portadora** | Tarjeta modular **AJV (`9.0 × 15.0 cm`)** diseñada en KiCad (`2 capas FR4`) | **Diseño KiCad** |
| **Mecánica / Actuación** | Chasis **MDF (`14.9 × 10.0 / 15.0 cm`, 3 mm)** + 2 ruedas $\varnothing 66\text{ mm}$ + caster frontal + 2 motores TT 1:48 | **En uso** |
| **Potencia y Regulación** | Pack `2S 18650` (7.4 V nominal) + Portapilas + Buck `MP1584EN` 5.0 V + Fusible 2 A + Switch ON/OFF | **En uso** |

### Justificación Técnica
- **ESP32-S3-DevKitC-1:** Aporta dos controladores I2C por hardware (`I2C0` para sensores de control a 50 Hz e `I2C1` aislado para las dos OLED), periférico I2S nativo para el `INMP441`, PWM LEDC a $20\text{ kHz}$ sin zumbido audible e instrucciones vectoriales preparadas para futuras tareas de voz/TinyML.
- **PCB Portadora Modular AJV (`9 × 15 cm`):** Elimina cableados sueltos propensos a falsos contactos, integra masa en estrella (`B.Cu`), keepout de antena RF de $15\text{ mm}$, desacoplo capacitivo ($470\text{ }\mu\text{F}$ + $100\text{ nF}$), fusible de $2\text{ A}$ y divisor `VBAT` para monitoreo en OLED.
- **Chasis MDF `14.9 × 10 / 15 cm`:** Con cabeza trasera en T de $15\text{ cm}$ que protege las ruedas y cintura frontal de $10\text{ cm}$ dentro de la cual calza exactamente la PCB AJV de $9\text{ cm}$ de ancho sobre separadores M3 de $28\text{ mm}$.

---

## 3. Actualización de percepción (2 dic 2026)

Se incorporó documentación y código para el entrenamiento YOLO de zapatos y la calibración de obstáculos con ToF:

- [`software/ai_training/docs/GUIA_ENTRENAMIENTO_YOLO.md`](../software/ai_training/docs/GUIA_ENTRENAMIENTO_YOLO.md): comandos, dataset, métricas, sesgos, calibración ToF y contrato de integración.
- [`software/ai_training/docs/REPORTE_ENTRENAMIENTO_2026-12-02.md`](../software/ai_training/docs/REPORTE_ENTRENAMIENTO_2026-12-02.md): reporte de la corrida ejecutada.
- [`software/ai_training/docs/GUIA_ENTRENAMIENTO_CAMARA_PROPIA.md`](../software/ai_training/docs/GUIA_ENTRENAMIENTO_CAMARA_PROPIA.md): captura, anotación y reentrenamiento con la cámara real.
- [`dataset_shoes/README.md`](../dataset_shoes/README.md): procedencia y regeneración del dataset (incluye `FOTOS/`).
- [`FOTOS/README.md`](../FOTOS/README.md): estado del material crudo y qué archivos están integrados.
- [`software/ai_training/tof/README.md`](../software/ai_training/tof/README.md): calibración ToF real/sintética, contrato de datos y seguridad.
- [`software/ai_training/training/robot_camera_tof_demo.py`](../software/ai_training/training/robot_camera_tof_demo.py): demo cámara + zapatos + sillas + ToF; no actúa motores.

> El mAP del detector se mide en Fashionpedia, no en la cámara del robot. El ToF está calibrado con datos sintéticos. La demo espera 3 zonas ToF y el firmware actual expone 2; la integración física no es plug-and-play.
