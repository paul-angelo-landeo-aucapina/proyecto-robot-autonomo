# Arquitectura Electrónica, PCB AJV (9 × 15 cm) y Distribución de Potencia — Robot Autónomo 2WD

Este documento define la arquitectura eléctrica, distribución de potencia, diseño **KiCad (`ajv_robot_2wd`)**, mapa de direcciones I2C/I2S y asignación de pines del **Robot Móvil Autónomo 2WD** sobre placa base **MDF (`14.9 × 10.0 / 15.0 cm`)** con tarjeta portadora modular **AJV (`9.0 × 15.0 cm`)**, microcontrolador **ESP32-S3-DevKitC-1**, driver **TB6612FNG**, IMU **MPU6050**, **2x sensores ToF VL53L0X**, **2x displays OLED SSD1306 I2C** y micrófono digital **INMP441**.

---

## 1. Topología del Sistema Eléctrico y Masa en Estrella (*Star Ground*)

La placa portadora modular **AJV (`90.0 × 150.0 mm`, 2 capas FR4 1 oz Cu)** centraliza la segregación de potencia, filtrado y buses digitales:
- La corriente motriz de los motores TT (`VM`, $7.4\text{ V} - 8.4\text{ V}$) ingresa por el terminal **J1 (`2S 18650`)**, atraviesa el interruptor general **J2**, el fusible rápido de **$2\text{ A}$ (`F1`)** y se desacopla junto al driver **TB6612FNG (`U2`)** mediante un capacitor electrolítico Low-ESR de **$470\text{ }\mu\text{F} / 16\text{ V}$ (`C1`)**.
- La electrónica lógica queda aislada mediante el módulo regulador Buck DC-DC **MP1584EN (`U3`)** ajustado a **$5.00\text{ V}$** (con capacitores de **$22\text{ }\mu\text{F}$** en entrada y salida) que alimenta el pin `5V` del **ESP32-S3-DevKitC-1 (`U1`)**.
- El regulador LDO nativo de `U1` entrega el riel lógico limpio de **$3.3\text{ V}$** (con capacitores cerámicos locales de **$100\text{ nF}$ X7R (`C4–C9`)** a $\le 2\text{ mm}$ de cada módulo activo).
- El plano de retorno **`GND`** ocupa de forma continua la capa inferior (`B.Cu`), manteniendo libre de cobre la zona de **$15\text{ mm}$** bajo la antena RF del `ESP32-S3-DevKitC-1` y los keepouts de **$6.0\text{ mm}$** en los 4 taladros de montaje M3.

```mermaid
graph TD
    Bat["Pack 2S Li-Ion 18650 (7.4V - 8.4V) [J1]"] --> SW["Interruptor General ON/OFF [J2]"]
    SW --> Fuse["Fusible Rápido 2.0 A [F1]"]

    Fuse -->|VM 7.4V + C1 470uF| TB["Driver Dual TB6612FNG [U2]"]
    Fuse -->|VM| Buck["Módulo Buck 5.0V MP1584EN [U3]"]
    Fuse -->|Divisor R5 100k / R6 47k| VBAT["GPIO 1 (VBAT_ADC)"]

    Buck -->|5.00V + C3 22uF| ESP["ESP32-S3-DevKitC-1 [U1]"]
    ESP -->|3.3V LDO + C5-C9 100nF| Bus3V3["Riel Lógico 3.3V"]

    TB --> MotL["Motor TT Izquierdo [J3]"]
    TB --> MotR["Motor TT Derecho [J4]"]

    ESP -->|I2C0 400 kHz: GPIO 8/9| BusI2C0["Bus I2C0 (Sensores)"]
    BusI2C0 --> IMU["MPU6050 GY-521 (0x68) [U4]"]
    BusI2C0 --> ToF1["VL53L0X Izq (XSHUT GPIO 10 -> 0x30) [J5]"]
    BusI2C0 --> ToF2["VL53L0X Der (XSHUT GPIO 11 -> 0x29) [J6]"]

    ESP -->|I2C1 400 kHz: GPIO 12/13| BusI2C1["Bus I2C1 (Pantallas OLED)"]
    BusI2C1 --> OLED1["SSD1306 #1 (0x3C) [J7]"]
    BusI2C1 -.->|Selector JP1/JP2: I2C1 0x3D o I2C0 0x3C| OLED2["SSD1306 #2 [J8]"]

    ESP -->|I2S: WS=4, SCK=5, SD=6| Mic["Micrófono INMP441 [U5]"]
```

---

## 2. Puntos Críticos de Hardware y Bus Dual I2C

### A. Secuencia de Arranque `XSHUT` para Dual `VL53L0X` (`I2C0`)
Ambos sensores `VL53L0X` comparten la dirección de fábrica `0x29`:
1. Al iniciar, `GPIO 10` (`XSHUT_L`) y `GPIO 11` (`XSHUT_R`) se mantienen en `LOW`.
2. Se activa `GPIO 10` (`HIGH`) y se reasigna el sensor izquierdo a **`0x30`** (`_tofLeft.begin(0x30, false, &Wire)`).
3. Se activa `GPIO 11` (`HIGH`) y el sensor derecho queda en **`0x29`**.

### B. Aislamiento de Displays Duales `SSD1306` (`I2C1` / Jumpers `JP1` y `JP2`)
- **Bus `I2C0` (`GPIO 8 SDA / GPIO 9 SCL`)**: reservado exclusivamente para los sensores críticos de navegación a $50\text{ Hz}$ (`MPU6050` en `0x68` y `2x VL53L0X` en `0x30`/`0x29`).
- **Bus `I2C1` (`GPIO 12 SDA / GPIO 13 SCL`)**: dedicado a las pantallas OLED (`SSD1306 #1` en `0x3C` y `SSD1306 #2` en `0x3D`). Si ambas pantallas `SSD1306` vienen soldadas de fábrica en `0x3C`, los jumpers **JP1** y **JP2** (`1×3` a $2.54\text{ mm}$) permiten conmutar la pantalla #2 al bus `I2C0` (`0x3C`) sin modificar resistencias SMD y sin colisión de direcciones.

### C. Micrófono `INMP441` (`I2S`) y Medición de Batería (`ADC1`)
- El micrófono `INMP441` opera por bus digital **I2S** (`GPIO 4/5/6`) con su pin `L/R` conectado a `GND` (canal izquierdo) y sus pistas trazadas lejos del conmutador `20 kHz` del `TB6612FNG` para evitar acoplamiento de zumbidos.
- La lectura de tensión `VBAT` usa el divisor `100 kΩ / 47 kΩ` hacia **`GPIO 1` (`ADC1_CH0`)**, evitando pines `ADC2` que quedan inhabilitados cuando se activa Wi-Fi en el ESP32-S3.

---

## 3. Matriz Completa de Conexionado (`ESP32-S3-DevKitC-1`, 44 pines)

| Pin Header | GPIO | Dispositivo Destino | Pin Destino | Función Técnica |
|---|---|---|---|---|
| **J1:21** | `5V` | Buck MP1584EN (`U3`) | `OUT+` (`5.0V`) | Alimentación regulada de 5.0 V |
| **J1:1,2** | `3V3` | Sensores, OLEDs, Mic, `TB6612 VCC` | `VCC / VDD` | Riel lógico regulado a 3.3 V |
| **J1:22, J3:1,21,22** | `GND` | Plano estrella `B.Cu` | `GND` | Retorno común de potencia y señal |
| **J1:12** | `GPIO 8` | `MPU6050`, `ToF 1`, `ToF 2` | `SDA` | Datos `I2C0` (400 kHz, pull-up 4.7 kΩ) |
| **J1:15** | `GPIO 9` | `MPU6050`, `ToF 1`, `ToF 2` | `SCL` | Reloj `I2C0` (400 kHz, pull-up 4.7 kΩ) |
| **J1:16** | `GPIO 10` | `VL53L0X` Izquierdo (`J5`) | `XSHUT` | Habilitación y reasignación a `0x30` |
| **J1:17** | `GPIO 11` | `VL53L0X` Derecho (`J6`) | `XSHUT` | Habilitación en dirección `0x29` |
| **J1:20** | `GPIO 14` | `MPU6050` (`U4`) | `INT` | Interrupción opcional de datos listos |
| **J1:18** | `GPIO 12` | `SSD1306 #1` (`J7`), `#2` (`JP2`) | `SDA` | Datos `I2C1` para displays OLED |
| **J1:19** | `GPIO 13` | `SSD1306 #1` (`J7`), `#2` (`JP1`) | `SCL` | Reloj `I2C1` para displays OLED |
| **J1:4** | `GPIO 4` | `INMP441` (`U5`) | `WS` | Reloj de palabra I2S (`LRCLK`) |
| **J1:5** | `GPIO 5` | `INMP441` (`U5`) | `SCK` | Reloj de bits I2S (`BCLK`) |
| **J1:6** | `GPIO 6` | `INMP441` (`U5`) | `SD` | Datos de audio I2S hacia ESP32-S3 |
| **J3:17** | `GPIO 47` | `TB6612FNG` (`U2`) | `STBY` | Habilitación del puente H (`HIGH` = activo) |
| **J1:9** | `GPIO 16` | `TB6612FNG` (`U2`) | `PWMA` | PWM Motor Izquierdo (LEDC 20 kHz, ch 0) |
| **J1:10** | `GPIO 17` | `TB6612FNG` (`U2`) | `AIN1` | Dirección 1 Motor Izquierdo |
| **J1:11** | `GPIO 18` | `TB6612FNG` (`U2`) | `AIN2` | Dirección 2 Motor Izquierdo |
| **J3:6** | `GPIO 42` | `TB6612FNG` (`U2`) | `PWMB` | PWM Motor Derecho (LEDC 20 kHz, ch 1) |
| **J3:7** | `GPIO 41` | `TB6612FNG` (`U2`) | `BIN1` | Dirección 1 Motor Derecho |
| **J3:8** | `GPIO 40` | `TB6612FNG` (`U2`) | `BIN2` | Dirección 2 Motor Derecho |
| **J3:4** | `GPIO 1` | Divisor `R5/R6` | `VBAT_ADC` | Lectura analógica `ADC1_CH0` de batería 2S |
| **J1:7,8, J3:5,9,18** | `GPIO 2, 7, 15, 21, 39` | Header Expansión (`J9`) | `SPARE` | Pines libres para futuras expansiones |

> [!NOTE]
> Pines reservados y excluidos del ruteo externo en `ESP32-S3-DevKitC-1`: `GPIO 0, 3, 45, 46` (strapping), `GPIO 19, 20` (USB OTG), `GPIO 26–37` (Flash / PSRAM Octal), `GPIO 38, 48` (LED RGB integrado) y `GPIO 43, 44` (UART0).

---

## 4. Archivos de Diseño KiCad (`hardware/electronics/`)

### A. Variante `AJV v2.0` — `ESP32-S3-DevKitC-1` Standalone + Dual OLED (`hardware/electronics/kicad/`)
- [`ajv_robot_2wd.kicad_pro`](kicad/ajv_robot_2wd.kicad_pro): Proyecto KiCad 10 con clases de red (`Default` $0.25\text{ mm}$, `Power_3V3` $0.50\text{ mm}$, `Power_HighCurrent` $0.80\text{ mm}$).
- [`ajv_robot_2wd.kicad_sch`](kicad/ajv_robot_2wd.kicad_sch): Esquemático completo verificado con **0 errores y 0 advertencias ERC**.
- [`ajv_robot_2wd.kicad_pcb`](kicad/ajv_robot_2wd.kicad_pcb): PCB 2 capas de **$90.0 \times 150.0\text{ mm}$** con ruteo a $45^\circ$, taladros M3 en $(18,\pm 37)\text{ mm}$ y $(124,\pm 37)\text{ mm}$ alineados al chasis MDF, verificado con **0 errores DRC y 0 redes sin conectar**.
- [`ajv_robot_2wd.step`](kicad/ajv_robot_2wd.step), [`ajv_robot_2wd_bom.csv`](kicad/ajv_robot_2wd_bom.csv) y [`gerbers/`](kicad/gerbers/): Exportables mecánicos 3D, lista de materiales y archivos de fabricación RS-274X + Excellon.

### B. Variante `AJV-PiZero v3.1` — `DOIT ESP32 DevKit v1 (30 pines)` + `Raspberry Pi Zero 2 W` + Cámara CSI-2 Fija + ToF Frontal/Trasero (`hardware/electronics/kicad_esp32_pizero/`)
- [`ajv_esp32_pizero.kicad_pro`](kicad_esp32_pizero/ajv_esp32_pizero.kicad_pro), [`ajv_esp32_pizero.kicad_sch`](kicad_esp32_pizero/ajv_esp32_pizero.kicad_sch) y [`ajv_esp32_pizero.kicad_pcb`](kicad_esp32_pizero/ajv_esp32_pizero.kicad_pcb): Placa portadora de **$90.0 \times 150.0\text{ mm}$** (mismo patrón M3 del chasis MDF) verificada con **0 infracciones ERC, 0 infracciones DRC y 0 elementos sin conectar**.
- **Arquitectura Distribuida de Visión Fija y Percepción Bidireccional**:
  - **Regulador Buck `5 V` (`U3 MP1584EN_5V_SYS`) + Fusible `2.5 A` (`F1`)**: Alimenta limpiamente la **Raspberry Pi Zero 2 W (`U6`, Face-Up con 4× M2.5)** y el **DOIT ESP32 DevKit v1 de 30 pines (`U1`)**, sin carga de servomotor al emplear mástil de cámara fija elevada (`-10°`).
  - **Distribución ToF Frontal (`J5`, `0°`, `0x30`) + Trasera (`J6` en borde trasero, `180°`, `0x29`)**: Permite medir simultáneamente distancia hacia pared/objetivo delantero y trasero y protege la marcha atrás (`NAV_BACKUP`).
  - **Puente Serial `UART2` Protegido ($3.3\text{ V}$)**: `GPIO 16 (RX2)` y `GPIO 17 (TX2)` del ESP32 se comunican con `GPIO 14 (TXD0)` y `GPIO 15 (RXD0)` de la Pi Zero 2 W a través de resistencias serie de $330\text{ }\Omega$ (`R8`, `R9`).
  - **Periféricos del Controlador ESP32 (`30 pines`)**: `TB6612FNG` (`STBY=25` con pull-down `R10` de $10\text{ k}\Omega$, `PWMA=18, AIN1=19, AIN2=23, PWMB=5, BIN1=26, BIN2=27`), `I2C0` (`SDA=21, SCL=22, XSHUT=32/33, INT=35`), `I2C1` (`SDA1=4, SCL1=14` para **1x pantalla OLED `SSD1306` en `0x3C`**, conector `J7`), micrófono `INMP441` (`SCK=15, WS=2, SD=39` usando `GPIO 39` solo-entrada para dejar `GPIO 12 MTDI` libre), sensor `VBAT` (`GPIO 34`) y expansión de 7 pines (`J9`, incluyendo `GPIO 13`).
- [`ajv_esp32_pizero.step`](kicad_esp32_pizero/ajv_esp32_pizero.step), [`ajv_esp32_pizero_bom.csv`](kicad_esp32_pizero/ajv_esp32_pizero_bom.csv) y [`gerbers/`](kicad_esp32_pizero/gerbers/): Modelo STEP 3D, lista de materiales BOM y 24 capas Gerber + archivo de taladros Excellon.

### C. Versión en Baquelita Perforada Simple Cara — KiCad 10 Nativo (`kicad_esp32_pizero_baquelita/`) y Mapas (`perfboard_pizero/`)
- **[`GUIA_PLACA_PERFORADA_PIZERO.md`](GUIA_PLACA_PERFORADA_PIZERO.md)**: Guía paso a paso para construir **`AJV-PiZero v3.1`** sobre placa perforada fenólica de una sola cara de cobre (`9 × 15 cm`, paso `2.54 mm`).
- **Proyecto KiCad 10 Nativo 100% *Through-Hole* ([`kicad_esp32_pizero_baquelita/`](kicad_esp32_pizero_baquelita/))**:
  - [`ajv_esp32_pizero_baquelita.kicad_pro`](kicad_esp32_pizero_baquelita/ajv_esp32_pizero_baquelita.kicad_pro), [`.kicad_sch`](kicad_esp32_pizero_baquelita/ajv_esp32_pizero_baquelita.kicad_sch) (**`0` infracciones ERC**), [`.kicad_pcb`](kicad_esp32_pizero_baquelita/ajv_esp32_pizero_baquelita.kicad_pcb) (**`0` infracciones DRC**, **`0` elementos no conectados**, `187 / 187` pads alineados exactos a grilla `2.54 mm`, `0` planos de cobre continuos).
  - **Estrella de Masa Formal (`Device:NetTie_2`)**: `NT1` (`PGND <-> SW_GND` junto a `J1-`) y `NT2` (`SW_GND <-> DGND`), más etapa anti-brownout **`1N5822` (`D2`) + `470 µF / 16 V` (`C10`)** alimentando `MP1584EN` (`U3`) y soporte `4× M2.5` para `RPi Zero 2 W Face-Up` (`U6`).
  - **Exportables para fabricación/armado**: [`ajv_esp32_pizero_baquelita_B_Cu_mirror.pdf`](kicad_esp32_pizero_baquelita/ajv_esp32_pizero_baquelita_B_Cu_mirror.pdf) (`1:1` espejado), [`ajv_esp32_pizero_baquelita_Top.pdf`](kicad_esp32_pizero_baquelita/ajv_esp32_pizero_baquelita_Top.pdf), [`ajv_esp32_pizero_baquelita_bom.csv`](kicad_esp32_pizero_baquelita/ajv_esp32_pizero_baquelita_bom.csv) (`43` ítems THT), [`ajv_esp32_pizero_baquelita.step`](kicad_esp32_pizero_baquelita/ajv_esp32_pizero_baquelita.step), [`gerbers/`](kicad_esp32_pizero_baquelita/gerbers/) y renders [`ajv_esp32_pizero_baquelita_top.png`](kicad_esp32_pizero_baquelita/ajv_esp32_pizero_baquelita_top.png) / [`ajv_esp32_pizero_baquelita_bottom.png`](kicad_esp32_pizero_baquelita/ajv_esp32_pizero_baquelita_bottom.png).
- **Mapas SVG/PNG y BOM manual (`perfboard_pizero/`)**: [`perfboard_pizero_layout.py`](perfboard_pizero/perfboard_pizero_layout.py), [`perfboard_top_layout.png`](perfboard_pizero/perfboard_top_layout.png), [`perfboard_bottom_busbars.png`](perfboard_pizero/perfboard_bottom_busbars.png) y [`ajv_esp32_pizero_perfboard_bom.csv`](perfboard_pizero/ajv_esp32_pizero_perfboard_bom.csv).

### D. Variante Compacta DIY 2 Capas (Planchado y Ácido Férrico) — `AJV-PiZero v3.2` (`hardware/electronics/kicad_esp32_pizero_diy2l/`)
- [`ajv_esp32_pizero_diy2l.kicad_pro`](kicad_esp32_pizero_diy2l/ajv_esp32_pizero_diy2l.kicad_pro), [`.kicad_dru`](kicad_esp32_pizero_diy2l/ajv_esp32_pizero_diy2l.kicad_dru), [`.kicad_sch`](kicad_esp32_pizero_diy2l/ajv_esp32_pizero_diy2l.kicad_sch) (**`0` infracciones ERC**) y [`.kicad_pcb`](kicad_esp32_pizero_diy2l/ajv_esp32_pizero_diy2l.kicad_pcb) (**`0` infracciones DRC**, **`0` elementos sin conectar**, **`0` problemas de paridad**).
- **Diseño para fabricación casera y componentes extraíbles (`75.0 × 140.0 mm`, 2 capas `F.Cu + B.Cu`)**: pistas de `0.80 mm` (señal), `1.20 mm` (`+3V3`, `+5V`, `MOT_*`) y `1.50 mm` (potencia/`PGND`/`SW_GND`), separación mínima `0.60 mm`, salidas de pads solo en `B.Cu`, zonas `DGND` en ambas caras con antena `U1` libre de cobre (`15 mm`), módulos `U1–U4` y `U6` sobre `espadines hembra`, borneras `KF301` (`J1–J4`) y **`98` vías de alambre soldado** (`Ø 2.20 mm`, taladro `0.90 mm`) listadas en [`fab/VIAS.txt`](kicad_esp32_pizero_diy2l/fab/VIAS.txt).
- **Exportables para planchado, taladrado y BOM ([`kicad_esp32_pizero_diy2l/fab/`](kicad_esp32_pizero_diy2l/fab/))**: [`B_Cu_toner_transfer.pdf`](kicad_esp32_pizero_diy2l/fab/B_Cu_toner_transfer.pdf) / [`.svg`](kicad_esp32_pizero_diy2l/fab/B_Cu_toner_transfer.svg), [`F_Cu_toner_transfer_mirrored.pdf`](kicad_esp32_pizero_diy2l/fab/F_Cu_toner_transfer_mirrored.pdf) / [`.svg`](kicad_esp32_pizero_diy2l/fab/F_Cu_toner_transfer_mirrored.svg), [`F_Silkscreen_assembly.pdf`](kicad_esp32_pizero_diy2l/fab/F_Silkscreen_assembly.pdf), [`MDF_drill_template_1_1.pdf`](kicad_esp32_pizero_diy2l/fab/MDF_drill_template_1_1.pdf), [`bom.csv`](kicad_esp32_pizero_diy2l/fab/bom.csv), [`ajv_esp32_pizero_diy2l.step`](kicad_esp32_pizero_diy2l/fab/ajv_esp32_pizero_diy2l.step), [`gerbers/`](kicad_esp32_pizero_diy2l/fab/gerbers/) y vistas [`board_top.png`](kicad_esp32_pizero_diy2l/fab/board_top.png) / [`board_bottom.png`](kicad_esp32_pizero_diy2l/fab/board_bottom.png).
- **Especificación BOM del Fusible Principal (`F1`)**:

  | Ref. | Componente y N.º de Parte Exacto | Ubicación Eléctrica | Footprint y Taladrado PCB | Notas de Compra y Montaje |
  |---|---|---|---|---|
  | **`F1`** | Fusible de vidrio **`5 × 20 mm`**, **`2.5 A`**, acción rápida (**`F`**), **`250 V`** — **Littelfuse `021702.5MXP`** *(serie `217`; **NO** `02172.50MXP`)* | Entre el interruptor general (**`VBAT_SW`**) y el riel de motores/buck (**`VM`**), protegiendo el pack **`2S 18650`** (`7.4 V` nominal, `8.4 V` máx.) | `AJV_Fuse_5x20mm_P17_78` (`ajv_diy2l_lib`): pads de **`2.8 mm`**, taladro **`1.2–1.3 mm`** (`1.3 mm` en el footprint), separación entre centros **`17.78 mm`** | Comprar portafusibles/clips para PCB de **`5 × 20 mm`** y **confirmar que su separación de pines coincida con `17.78 mm` antes de taladrar**. Las fuentes consultadas indican `250 V AC` y `35 A` de poder de corte; no se halló un valor DC explícito, pero `8.4 V` está muy por debajo. |

---

## 5. Presupuesto de Potencia y Autonomía (`2S 18650 @ 2000 mAh`)

- **Capacidad del Pack Evaluado:** `2x 18650` de $3.7\text{ V}$ a $2000\text{ mAh}$ en serie (`2S` = $7.4\text{ V}$ nominal, $14.80\text{ Wh}$ nominales / $13.02\text{ Wh}$ útiles al $88\%$ DoD, celdas de descarga continua $\ge 5\text{ A}$).
- **Variante `AJV v2.0` (`ESP32-S3` Standalone + Dual OLED + `INMP441`)**:
  - Consumo total medio (lógica $1.03\text{ W}$ + motores en crucero $3.20\text{ W}$): $\sim 4.40\text{ W}$ ($\sim 0.59\text{ A}$ en batería `2S`) $\rightarrow$ **$\sim 178\text{ minutos}$ ($2.96\text{ horas}$)**.
- **Variante `AJV-PiZero v3.1` (`DOIT ESP32 30P` + `RPi Zero 2 W` + Cámara CSI-2 Fija + ToF Frontal/Trasero + `1x OLED` + `INMP441`)**:
  - La pantalla OLED única (`0x3C`, $\sim 0.065\text{ W}$) y el micrófono `INMP441` ($\sim 0.005\text{ W}$) suman apenas **$0.07\text{ W}$ (< $1\%$ del consumo total)**.
  - Consumo total medio (Pi Zero 2 W con inferencia NCNN + cámara $2.50\text{ W}$ + ESP32 sin Wi-Fi $0.40\text{ W}$ + sensores/OLED/Mic $0.21\text{ W}$ convertidos a $\eta = 86\% \rightarrow 3.62\text{ W}$ en batería, más $3.20\text{ W}$ motrices): **$6.82\text{ W}$ ($\sim 0.92\text{ A}$ medios en `2S`, picos transitorios $\sim 2.40\text{ A}$ con fusible `F1` de $2.5\text{ A}$)** $\rightarrow$ **$\sim 115\text{ minutos}$ ($1.91\text{ horas}$)** de autonomía continua.
