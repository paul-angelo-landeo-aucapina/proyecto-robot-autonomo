# Plataforma Robótica Móvil Autónoma 2WD (`proyecto-robot-autonomo`)

<div align="center">

![ESP32-S3](https://img.shields.io/badge/ESP32--S3--DevKitC-E7352C?style=for-the-badge&logo=espressif&logoColor=white)
![KiCad 10](https://img.shields.io/badge/KiCad_10-314CB0?style=for-the-badge&logo=kicad&logoColor=white)
![C++17](https://img.shields.io/badge/C%2B%2B17-00599C?style=for-the-badge&logo=c%2B%2B&logoColor=white)
![Python 3.12](https://img.shields.io/badge/Python_3.12-3776AB?style=for-the-badge&logo=python&logoColor=white)
![PlatformIO](https://img.shields.io/badge/PlatformIO-FF7800?style=for-the-badge&logo=platformio&logoColor=white)
![ROS 2 Jazzy](https://img.shields.io/badge/ROS_2_Jazzy-22314E?style=for-the-badge&logo=ros&logoColor=white)
![Gazebo Harmonic](https://img.shields.io/badge/Gazebo_Harmonic-FF6F00?style=for-the-badge&logo=gazebo&logoColor=white)
![FreeCAD](https://img.shields.io/badge/FreeCAD_1.1-CB333B?style=for-the-badge&logo=freecad&logoColor=white)
![OpenSCAD](https://img.shields.io/badge/OpenSCAD-F0D24F?style=for-the-badge&logo=openscad&logoColor=black)
![Licencia MIT](https://img.shields.io/badge/Licencia-MIT-green?style=for-the-badge)

**Plataforma robótica móvil autónoma diferencial (2WD + rueda loca frontal) sobre chasis MDF (`14.9 × 10.0 / 15.0 cm`) y tarjeta portadora modular AJV (`9.0 × 15.0 cm`) en KiCad, equipada con `ESP32-S3-DevKitC-1`, doble pantalla OLED `SSD1306`, micrófono digital I2S `INMP441`, percepción láser dual `VL53L0X` y estabilización inercial `MPU6050`.**

</div>

---

## 1. Visión General y Arquitectura del Sistema

El proyecto integra diseño mecánico paramétrico en MDF e impresión 3D, diseño electrónico profesional en KiCad (PCB de 2 capas con masa en estrella), firmware embebido en tiempo real a $50\text{ Hz}$ y simulación física:

- **Cinemática Diferencial (Chasis MDF + Caster Frontal):** Chasis base de **MDF cortado láser ($149.0\text{ mm}$ largo × $100.0\text{ mm}$ cintura frontal-media / $150.0\text{ mm}$ cabeza trasera en T × $3.0\text{ mm}$ espesor)**, 2 ruedas motrices ($\varnothing 66.0\text{ mm}$, ancho $26.0\text{ mm}$, vía $W_{track} = 130.0\text{ mm}$) con motores TT $1:48$ y rueda loca frontal (*caster ball*, batalla longitudinal $L_{wb} = 68.0\text{ mm}$).
- **Tarjeta Portadora Modular AJV (`9.0 × 15.0 cm`, KiCad 10):** PCB de 2 capas (`90.0 × 150.0 mm`) montada elevada sobre 4 separadores M3 de $28.0\text{ mm}$, entrando íntegra dentro de la cintura de $100.0\text{ mm}$ sin interferir con las ruedas ni la batería `2S 18650`. Incorpora plano continuo de tierra `GND` (`B.Cu`), keepout RF de $15\text{ mm}$ para la antena del ESP32-S3, keepouts M3 de $6.0\text{ mm}$, ruteo a $45^\circ$ y desacoplo capacitivo ($470\text{ }\mu\text{F}$ + $100\text{ nF}$).
- **Unidad de Cómputo (`ESP32-S3-DevKitC-1`):** Microcontrolador dual-core de 44 pines que separa los buses por hardware: **`I2C0` (`GPIO 8/9`)** a $400\text{ kHz}$ exclusivo para sensores de navegación (`MPU6050` + `2x VL53L0X`), **`I2C1` (`GPIO 12/13`)** dedicado a las **2 pantallas OLED `SSD1306`** (sin bloquear el lazo de control de $50\text{ Hz}$), **`I2S` (`GPIO 4/5/6`)** para el micrófono **`INMP441`** y PWM LEDC a $20\text{ kHz}$ para el puente H `TB6612FNG`.
- **Percepción Dual ToF + Estabilización Inercial (`Heading Hold PI`):** Dos sensores láser **VL53L0X** a $\pm 20^\circ\text{ yaw} / +3^\circ\text{ pitch}$ con arranque secuencial vía `XSHUT` (`GPIO 10 -> 0x30`, `GPIO 11 -> 0x29`) y controlador PI sobre $\omega_z$ (`MPU6050 0x68`) con convención unificada `REP-103` ($+Z$ antihorario).
- **Visualización Dual OLED y Audio I2S:** Pantalla #1 (`0x3C`) dedicada a estado FSM, barras ToF L/R y rumbo; Pantalla #2 (`0x3D` o jumper `JP1/JP2` a `I2C0 0x3C`) dedicada a tensión de batería `2S` (`GPIO 1 ADC1`) y nivel RMS en vivo del micrófono `INMP441`.
- **Bandeja Superior Compacta:** Plataforma porta-objetos de $105.0 \times 85.0\text{ mm}$ centrada en $X = 85.0\text{ mm}$, manteniendo $\sim 65.7\%$ de carga normal en el eje motriz y $\sim 34.3\%$ en la rueda loca frontal.

---

## 2. Stack Tecnológico

| Categoría | Tecnología | Versión / Detalle | Rol en el Proyecto |
|---|---|---|---|
| **Microcontrolador** | `ESP32-S3-DevKitC-1` | 44 pines, Dual Core 240 MHz, 3.3 V | Lazo de control 50 Hz, `I2C0` + `I2C1`, `I2S` DMA y PWM LEDC 20 kHz |
| **EDA / Diseño PCB** | **KiCad** | 10.0.8 (Esquemático + PCB 2 capas) | Diseño de PCB modular AJV (`90 × 150 mm`), ERC/DRC, Gerbers y STEP |
| **Firmware Embebido** | C++17 (PlatformIO / Arduino) | Core `esp32:esp32` 3.x | Control de motores, ToF, IMU, `DisplayManager` dual OLED y `AudioManager` |
| **Displays & Audio** | `2x SSD1306` + `INMP441` | I2C 128×64 + I2S 24-bit 16 kHz | Telemetría visual embarcada y captura acústica libre de ruido PWM |
| **CAD Mecánico** | FreeCAD 1.1 + OpenSCAD | B-Rep STEP/FCStd + CSG STL | Chasis MDF (`14.9 × 10/15 cm`), carcasa con ventanas OLED/ToF y plato |
| **Simulación e IA** | Python 3.12 + Gazebo + PyTorch | SDF 1.8 / ROS 2 Jazzy / DQN | Modelado estructural MDF, simulación física 3D y políticas PI/RL |

---

## 3. Componentes Electrónicos, Topología y Pinout (`ESP32-S3-DevKitC-1`)

### A. Lista de Materiales (BOM)

| Componente | Especificación Técnica | Función en el Robot | Cant. |
|---|---|---|:---:|
| **ESP32-S3-DevKitC-1** | 44 pines (`2×22`), Dual Core 240 MHz, 3.3 V | Microcontrolador principal (`I2C0`, `I2C1`, `I2S`, PWM) | 1 |
| **PCB Portadora AJV** | FR4 2 capas, `90.0 × 150.0 mm`, diseño KiCad | Interconexión modular, Star Ground, desacoplo y fusible | 1 |
| **Displays OLED `SSD1306`** | 0.96" `128×64` I2C (`0x3C` / `0x3D`) | Telemetría visual embarcada (estado, ToFs, batería, audio) | 2 |
| **Micrófono `INMP441`** | MEMS digital I2S (`SCK, WS, SD`) | Captura acústica digital inmune al ruido de motores | 1 |
| **Sensor IMU `MPU6050`** | Módulo GY-521 6-DOF (`I2C0 0x68`) | Medición de $\omega_z$ para Heading Hold PI y giros $\pm 90^\circ$ | 1 |
| **Sensores ToF `VL53L0X`** | Emisor VCSEL 940 nm (`0x30` y `0x29`) | Detección milimétrica frontal izquierda y derecha | 2 |
| **Driver `TB6612FNG`** | Doble puente H MOSFET (1.2 A cont., 3.2 A pico) | Etapa de potencia de motores con *Short-Brake* | 1 |
| **Chasis MDF + Rodadura** | MDF `14.9 × 10/15 × 0.3 cm` + 2 ruedas $\varnothing 66\text{ mm}$ + caster | Plataforma base con cabeza trasera en T y proa frontal | 1 |
| **Motores TT 1:48** | Reductora spur 1:48, 6.0 V, 0.12 N·m | Actuación motriz de tracción trasera-media | 2 |
| **Pack `2S 18650` + Buck 5 V** | 2x Li-Ion 3.7 V (`7.4 V`, `2200 mAh`) + `MP1584EN` | Alimentación primaria regulada a 5.0 V y riel `VM` | 1 |
| **Fusible `F1` (`AJV-PiZero` / DIY 2L)** | Fusible de vidrio `5 × 20 mm`, `2.5 A`, acción rápida (`F`), `250 V` (**Littelfuse `021702.5MXP`**, serie `217`; no `02172.50MXP`) + clips PCB `5 × 20 mm` | Protección entre `VBAT_SW` (interruptor) y `VM` (motores/buck) para pack `2S 18650` (`7.4 V` nom., `8.4 V` máx.). Footprint `AJV_Fuse_5x20mm_P17_78`: pads `2.8 mm`, taladro `1.2–1.3 mm`, paso `17.78 mm` (confirmar paso en los clips antes de taladrar; hojas consultadas: `250 V AC`, `35 A` poder de corte, sin dato DC explícito, `8.4 V` muy por debajo) | 1 |
| **Protección y Pasivos** | Fusible 2 A (`AJV v2.0`), switch ON/OFF, $470\text{ }\mu\text{F}$, $22\text{ }\mu\text{F}$, $100\text{ nF}$, `4.7k`/`100k`/`47k` | Protección sobrecorriente, filtrado y divisor `VBAT` | — |

### B. Topología Eléctrica (Star Ground en `B.Cu`)

```mermaid
graph TD
    Bat["Pack 2S 18650 (7.4V - 8.4V) [J1]"] --> SW["Switch ON/OFF [J2]"]
    SW --> Fuse["Fusible 2.0 A [F1]"]
    Fuse -->|VM + C1 470uF| TB["TB6612FNG [U2]"]
    Fuse -->|VM| Buck["Buck 5.0V MP1584EN [U3]"]
    Fuse -->|R5 100k / R6 47k| VBAT["GPIO 1 (VBAT_ADC)"]
    Buck -->|5.0V| ESP["ESP32-S3-DevKitC-1 [U1]"]
    ESP -->|3.3V LDO| Rail["Bus Lógico 3.3V"]

    TB --> ML["Motor Izquierdo [J3]"]
    TB --> MR["Motor Derecho [J4]"]

    ESP -->|I2C0: GPIO 8/9| I2C0["Bus I2C0 (Sensores 400 kHz)"]
    I2C0 --> IMU["MPU6050 (0x68)"]
    I2C0 --> ToF1["VL53L0X Izq (XSHUT=10 -> 0x30)"]
    I2C0 --> ToF2["VL53L0X Der (XSHUT=11 -> 0x29)"]

    ESP -->|I2C1: GPIO 12/13| I2C1["Bus I2C1 (Displays 400 kHz)"]
    I2C1 --> O1["OLED 1 SSD1306 (0x3C)"]
    I2C1 -.->|Jumper JP1/JP2: I2C1 0x3D o I2C0 0x3C| O2["OLED 2 SSD1306"]

    ESP -->|I2S: WS=4, SCK=5, SD=6| Mic["Micrófono INMP441"]
```

### C. Matriz Completa de Pines (`ESP32-S3-DevKitC-1`)

| Pin / GPIO | Dispositivo Destino | Señal | Función Técnica |
|---|---|---|---|
| **`5V` (`J1:21`)** | Buck `MP1584EN` (`U3`) | `OUT+` | Alimentación principal regulada a `5.0 V` |
| **`3V3` (`J1:1,2`)** | Sensores, OLEDs, Mic, `TB6612` | `VCC/VDD` | Riel lógico regulado a `3.3 V` |
| **`GND`** | Plano `B.Cu` | `GND` | Masa unificada con zona libre de cobre bajo antena RF |
| **`GPIO 8 / 9`** | `MPU6050`, `ToF 1`, `ToF 2` | `SDA0 / SCL0` | Bus `I2C0` a `400 kHz` con pull-ups `4.7 kΩ` |
| **`GPIO 10 / 11`** | `VL53L0X` Izq / Der | `XSHUT_L / R` | Arranque secuencial (`0x30` y `0x29`) |
| **`GPIO 14`** | `MPU6050` | `INT` | Interrupción opcional de datos listos |
| **`GPIO 12 / 13`** | `SSD1306 #1` y `#2` (`JP1/JP2`) | `SDA1 / SCL1` | Bus `I2C1` dedicado para pantallas OLED |
| **`GPIO 4 / 5 / 6`** | `INMP441` (`U5`) | `WS / SCK / SD` | Bus de audio digital I2S a `16 kHz` |
| **`GPIO 47`** | `TB6612FNG` | `STBY` | Habilitación del puente H (`HIGH` = activo) |
| **`GPIO 16 / 17 / 18`** | `TB6612FNG` | `PWMA / AIN1 / AIN2` | Control de velocidad (`20 kHz`) y giro Motor Izquierdo |
| **`GPIO 42 / 41 / 40`** | `TB6612FNG` | `PWMB / BIN1 / BIN2` | Control de velocidad (`20 kHz`) y giro Motor Derecho |
| **`GPIO 1`** | Divisor resistivo | `VBAT_ADC` | Lectura `ADC1_CH0` de voltaje de batería `2S` |
| **`GPIO 2, 7, 15, 21, 39`** | Header `J9` | `EXPANSION` | Pines GPIO libres disponibles en tarjeta portadora |

---

## 4. Rutas a Modelos CAD y KiCad

- **Diseño Electrónico KiCad (2 Variantes):**
  - **Variante A (`AJV v2.0` — `ESP32-S3-DevKitC-1` + Dual OLED):** [`hardware/electronics/kicad/`](hardware/electronics/kicad/) (`ajv_robot_2wd.kicad_pro`, `.kicad_sch`, `.kicad_pcb`, `ajv_robot_2wd.step`, `ajv_robot_2wd_bom.csv` y `gerbers/`).
  - **Variante B (`AJV-PiZero v3.1` — `DOIT ESP32 DevKit v1 30P` + `Raspberry Pi Zero 2 W` + Cámara CSI-2 Fija + ToF Frontal/Trasero + `1x OLED SSD1306` + `INMP441`):** [`hardware/electronics/kicad_esp32_pizero/`](hardware/electronics/kicad_esp32_pizero/) (`ajv_esp32_pizero.kicad_pro`, `.kicad_sch`, `.kicad_pcb`, `ajv_esp32_pizero.step`, `ajv_esp32_pizero_bom.csv` y `gerbers/`).
  - **Versión Baquelita Simple Cara en KiCad 10 (`AJV-PiZero v3.1`):** Proyecto nativo [`hardware/electronics/kicad_esp32_pizero_baquelita/`](hardware/electronics/kicad_esp32_pizero_baquelita/) (grilla `2.54 mm`, `0` errores ERC/DRC, estrella formal `NT1`/`NT2` `PGND`/`SW_GND`/`DGND`, `1N5822` + `470 µF`, PDF espejado `B.Cu` `1:1`, STEP, Gerbers y BOM de `43` ítems THT), guía [`GUIA_PLACA_PERFORADA_PIZERO.md`](hardware/electronics/GUIA_PLACA_PERFORADA_PIZERO.md) y diagramas de apoyo en [`hardware/electronics/perfboard_pizero/`](hardware/electronics/perfboard_pizero/).
  - **Versión DIY 2 Capas para Planchado y Ácido Férrico (`AJV-PiZero v3.2`):** Proyecto compacto [`hardware/electronics/kicad_esp32_pizero_diy2l/`](hardware/electronics/kicad_esp32_pizero_diy2l/) (`100.0 × 150.0 mm`, cobre de **doble cara**, `0` infracciones ERC/DRC y `0` pads sin conectar con el plano DGND guardado y exportado relleno, perfil de reglas **A**: pistas de señal `0.50 mm` con separación `0.45 mm`, `84` vías de alambre soldado `Ø 1.80 mm` sobre `664` segmentos frente a `107` vías del perfil anterior; el objetivo de `≤ 35` vías **no** se alcanzó), zócalos hembra + borneras `KF301`, `U6` Raspberry Pi Zero 2 W en modo **Face-Down** (hembra `2×20`, **sin agujeros M2.5**; la Pi queda en voladizo y el compromiso mecánico fue aceptado por el usuario), fusible **`F1` `Littelfuse 021702.5MXP`** y carpeta `fab/` regenerada con un cupón de prueba de grabado. **Advertencia:** el anillo de vía de `0.45 mm` exige registro con pines entre las dos caras y el resultado de tóner/ácido aún no está verificado; probar primero `etch_test_coupon` por ambas caras. Las hojas de tóner incluyen 4 marcas internas en los centros M3 H1–H4 para el registro. Resultados, aclaración del relleno persistido, procedimiento de registro, experimentos de enrutado, cableado externo (`J1–J6`, `J9`) y montaje Face-Down: ver la sección D de [`hardware/electronics/README.md`](hardware/electronics/README.md).
- **Modelos Mecánicos CAD:** [`hardware/mechanics/CADs/`](hardware/mechanics/CADs/):

| Componente Mecánico | FreeCAD (`.FCStd`) | STEP (`.step`) | OpenSCAD (`.scad`) | Malla STL / Corte 2D | Descripción |
|---|---|---|---|---|---|
| **Chasis Base MDF** | [`chasis_base_mdf_149x150.FCStd`](hardware/mechanics/CADs/fcstd/chasis_base_mdf_149x150.FCStd) | [`chasis_base_mdf_149x150.step`](hardware/mechanics/CADs/step/chasis_base_mdf_149x150.step) | [`chasis_base_mdf_2wd.scad`](hardware/mechanics/CADs/scad/chasis_base_mdf_2wd.scad) | [`chasis_base_mdf_149x150.stl`](hardware/mechanics/CADs/stl/chasis_base_mdf_149x150.stl) | Base MDF (`149 × 100/150 × 3 mm`), T trasera 15 cm y separadores PCB |
| **Carcasa Externa (`v2.0` Dual ToF)** | [`carcasa_externa_2wd.FCStd`](hardware/mechanics/CADs/fcstd/carcasa_externa_2wd.FCStd) | [`carcasa_externa_2wd.step`](hardware/mechanics/CADs/step/carcasa_externa_2wd.step) | [`carcasa_externa_2wd.scad`](hardware/mechanics/CADs/scad/carcasa_externa_2wd.scad) | [`carcasa_externa_2wd.stl`](hardware/mechanics/CADs/stl/carcasa_externa_2wd.stl) | Carcasa (`152×104×74 mm`) con cunas ToF $\pm 20^\circ$, ventanas OLED y puerto mic |
| **Carcasa `AJV-PiZero` (`F/R` ToF)** | [`carcasa_externa_pizero_2wd.FCStd`](hardware/mechanics/CADs/fcstd/carcasa_externa_pizero_2wd.FCStd) | [`carcasa_externa_pizero_2wd.step`](hardware/mechanics/CADs/step/carcasa_externa_pizero_2wd.step) | [`carcasa_externa_2wd.scad`](hardware/mechanics/CADs/scad/carcasa_externa_2wd.scad) | [`carcasa_externa_pizero_2wd.stl`](hardware/mechanics/CADs/stl/carcasa_externa_pizero_2wd.stl) | Carcasa con ToF Frontal (`0°`) + Trasero (`180°`), `1x OLED` centrada y ranura flex CSI-2 |
| **Plato Porta-Objetos** | [`plato_porta_objetos_2wd.FCStd`](hardware/mechanics/CADs/fcstd/plato_porta_objetos_2wd.FCStd) | [`plato_porta_objetos_2wd.step`](hardware/mechanics/CADs/step/plato_porta_objetos_2wd.step) | [`plato_porta_objetos_2wd.scad`](hardware/mechanics/CADs/scad/plato_porta_objetos_2wd.scad) | [`plato_porta_objetos_2wd.stl`](hardware/mechanics/CADs/stl/plato_porta_objetos_2wd.stl) | Bandeja compacta (`105 × 85 × 8 mm`) centrada en `X = 85 mm` |
| **Mástil Cámara Fija (3D)** | [`soporte_camara_fija.FCStd`](hardware/mechanics/CADs/fcstd/soporte_camara_fija.FCStd) | [`soporte_camara_fija.step`](hardware/mechanics/CADs/step/soporte_camara_fija.step) | [`soporte_camara_fija.scad`](hardware/mechanics/CADs/scad/soporte_camara_fija.scad) | [`soporte_camara_fija.stl`](hardware/mechanics/CADs/stl/soporte_camara_fija.stl) | Mástil rígido elevado ($38\text{ mm}$, $-10^\circ$) para cámara CSI-2 (`25×24 mm`) |
| **Kit Cámara Fija en MDF (`3 mm`)** | — | — | [`soporte_camara_fija_mdf_corte.scad`](hardware/mechanics/CADs/scad/soporte_camara_fija_mdf_corte.scad) | [`soporte_camara_fija_mdf.dxf`](hardware/mechanics/CADs/dxf/soporte_camara_fija_mdf.dxf) / [`.svg`](hardware/mechanics/CADs/dxf/soporte_camara_fija_mdf.svg) | Kit plano encastrable (*finger-joint*) para corte láser en MDF de `3.0 mm` |
| **Ensamble Completo** | — | — | [`ensamblaje_robot_2wd_completo.scad`](hardware/mechanics/CADs/scad/ensamblaje_robot_2wd_completo.scad) | [`ensamblaje_completo_2wd.stl`](hardware/mechanics/CADs/stl/ensamblaje_completo_2wd.stl) | Ensamble maestro MDF + PCB `9×15 cm` + mástil elevado + ToF F/R + carcasa |

---

## 5. Estructura del Repositorio

```text
proyecto-robot-autonomo/
├── README.md
├── LICENSE
├── docs/README.md
├── hardware/
│   ├── electronics/
│   │   ├── README.md
│   │   └── kicad/
│   │       ├── ajv_robot_2wd.kicad_pro / .kicad_sch / .kicad_pcb
│   │       ├── ajv_lib.kicad_sym / ajv_lib.pretty/
│   │       ├── ajv_robot_2wd.step / ajv_robot_2wd_bom.csv
│   │       └── gerbers/
│   └── mechanics/
│       ├── README.md
│       ├── CADs/ (fcstd/, step/, scad/, stl/, generate_freecad_2wd.py)
│       └── calculations/ (simulacion_fisica_robot_2wd.py, curvas_rendimiento_robot_2wd.png)
├── software/
│   ├── README.md
│   ├── firmware/
│   │   ├── u1_baquelita/ (u1_baquelita.ino, main.cpp, robot_config.h, tb6612_driver.*, sensor_manager.*, navigation_controller.*)
│   │   ├── u_s3_tinyml/ (u_s3_tinyml.ino, tinyml_tof_nav_model.h, tof_tinyml_inference.h, tinyml_route_node_app.hpp)
│   │   └── platformio.ini (esp32doit-devkit-v1, esp32-s3-tinyml-node)
│   └── ai_training/ (worlds/, models/robot_diferencial.urdf.xacro, launch/, training/, tof/, tools/, policies/, docs/)
├── dataset_shoes/ (dataset YOLO de zapatos: images/, labels/, data.yaml, README.md)
├── FOTOS/ (material crudo: zapatos, sillas, mochilas, manos; ver README.md)
└── app/README.md
```

---

## 6. Guía Rápida de Verificación y Compilación

### A. Simulación Física MDF (`Python`)
```bash
python3 hardware/mechanics/calculations/simulacion_fisica_robot_2wd.py --payload 1.0
```

### B. Verificación KiCad (`kicad-cli`)
```bash
kicad-cli sch erc --format json -o ajv.erc.json hardware/electronics/kicad/ajv_robot_2wd.kicad_sch
kicad-cli pcb drc --format json --refill-zones -o ajv.drc.json hardware/electronics/kicad/ajv_robot_2wd.kicad_pcb
```

### C. Compilación de Firmware (`PlatformIO` / `ESP32-S3-DevKitC-1`)
```bash
cd software/firmware
pio run
pio run --target upload
pio device monitor -b 115200
```

Comandos seriales a `115200 baudios`: `s` (iniciar navegación), `x` (frenar), `c` (recalibrar giróscopo), `r` (reiniciar rumbo a $0^\circ$), `h` (ayuda).

---

## 7. Detección de zapatos y obstáculos (YOLO + ToF) - 2 dic 2026

Se añadió y ejecutó un pipeline completo de visión y calibración para el robot:

- **Cámara + YOLO:** `dataset_shoes/` (578 imágenes: 560 Fashionpedia + 18 derivadas de `FOTOS/`; 494 train / 84 val; 796 / 144 cajas) y `software/ai_training/training/train_indoor_yolo.py`. Modelo base: `software/ai_training/models/robot_shoes_best.pt` (mAP50 0.805 en validación Fashionpedia); NCNN para Raspberry Pi: `software/ai_training/models/robot_shoes_ncnn_model/`.
- **Fotos del usuario:** `FOTOS/` tiene 47 archivos y fue reorganizada; solo 10 están en `dataset_shoes` (5 zapatos + 5 sillas como negativos). El dataset conserva 18 archivos de la integración original (9 zapatos + 9 negativos). La validación COCO de sillas es un smoke test, no un benchmark.
- **Dataset multiclase:** `dataset_robot/` (person, shoe, backpack, chair) tiene 1091 train / 309 val; el entrenamiento `robot_vision` está en curso y sus métricas aún no están validadas. Flujo de captura real en [`GUIA_ENTRENAMIENTO_CAMARA_PROPIA.md`](software/ai_training/docs/GUIA_ENTRENAMIENTO_CAMARA_PROPIA.md).
- **ToF:** `software/ai_training/tof/tof_calibration.py` calibra umbrales `caution_cm`/`critical_cm` y filtro temporal a partir de muestras etiquetadas; `tof_model.json` es el modelo activo, **calibrado con datos sintéticos**. Falta recalibrar con los VL53L0X reales.
- **Demo integrada:** `software/ai_training/training/robot_camera_tof_demo.py` fusiona zapatos, sillas (opcional con `--chairs`) y ToF, y muestra acciones seguras. **No envía comandos a los motores.**
- **Documentación:** [`software/ai_training/docs/GUIA_ENTRENAMIENTO_YOLO.md`](software/ai_training/docs/GUIA_ENTRENAMIENTO_YOLO.md), [`REPORTE_ENTRENAMIENTO_2026-12-02.md`](software/ai_training/docs/REPORTE_ENTRENAMIENTO_2026-12-02.md) y [`FOTOS/README.md`](FOTOS/README.md).

Comando rápido con la cámara de la laptop:

```powershell
.\.venv\Scripts\python.exe software\ai_training\training\robot_camera_tof_demo.py --model software\ai_training\models\robot_shoes_best.pt --source 0 --chairs
```

> **Limitaciones:** el modelo actual es un bootstrap con fotos de moda y aula; antes de competir hay que capturar imágenes reales a la altura del robot y recalibrar el ToF con obstáculos reales. El firmware expone 2 sensores ToF (frontal/trasero o 2 frontales), mientras la demo espera 3 zonas (`izquierda`, `centro`, `derecha`): la integración física requiere un adaptador o un contrato único de sensores.

---

## 8. Dataset multiclase y entrenamiento con tu cámara

Se añadió un pipeline limpio de **4 clases** (`person`, `shoe`, `backpack`, `chair`) en `dataset_robot/`:

- **Origen:** Fashionpedia (zapatos) + COCO 2017 (personas/mochilas/sillas) + `FOTOS/` del usuario.
- **Balance:** 1091 train / 309 val; se aplica `--cls-pw 0.5` para compensar el desbalance.
- **Calidad:** se rechazaron las etiquetas automáticas de `dataset_indoor` porque ponían zapatos/manos/piernas como `person`; se filtraron cajas COCO muy ocluidas.
- **Cámara real:** captura, anotación e importación con `capture_camera_frames.py`, `annotate_camera_frames.py` e `import_camera_frames.py`.
- **Evaluación:** `evaluate_robot_model.py` reporta métricas por clase y matriz de confusión.

Guía paso a paso: [`software/ai_training/docs/GUIA_ENTRENAMIENTO_CAMARA_PROPIA.md`](software/ai_training/docs/GUIA_ENTRENAMIENTO_CAMARA_PROPIA.md).

```powershell
# Capturar con la cámara real
.\.venv\Scripts\python.exe software\ai_training\training\capture_camera_frames.py --camera 0

# Anotar
.\.venv\Scripts\python.exe software\ai_training\training\annotate_camera_frames.py --source work\camera_capture\sesion1

# Importar y reentrenar (misma receta que la corrida robot_vision en curso)
.\.venv\Scripts\python.exe software\ai_training\training\import_camera_frames.py --source work\camera_capture\sesion1
.\.venv\Scripts\python.exe software\ai_training\training\train_indoor_yolo.py --data dataset_robot\data.yaml --model yolo11n.pt --epochs 20 --imgsz 512 --batch 16 --device cpu --workers 0 --patience 8 --lr0 0.001 --freeze 0 --cls-pw 0.5 --cache ram --name robot_vision
```

> Ningún dataset garantiza ausencia total de sesgos. La validación debe hacerse por clase y, preferiblemente, con fotos nuevas tomadas por la cámara del robot, no con imágenes usadas en entrenamiento.
