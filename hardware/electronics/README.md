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
- **Diseño para fabricación casera y componentes extraíbles (`100.0 × 150.0 mm`, 2 capas `F.Cu + B.Cu`, `4` agujeros de montaje `M3` `H1–H4` de `Ø 3.2 mm` en el patrón del chasis MDF: `74 × 106 mm`, en `(13, 26)`, `(87, 26)`, `(13, 132)` y `(87, 132)` mm desde la esquina de la placa)**: perfil de reglas **A** (`scripts/diy_rules.py`, fuente única de verdad): pistas de señal `0.50 mm` con separación `0.45 mm`; potencia sin cambios, `1.20 mm` (`+3V3`, `+5V`, `MOT_*`) y `1.50 mm` (`VBAT_RAW`, `VBAT_SW`, `VM`, `VIN_BUCK`, `PGND`, `SW_GND`); zona `DGND` con separación `0.60 mm`. Salidas de pads solo en `B.Cu`, zonas `DGND` en ambas caras con antena `U1` libre de cobre (`15 mm`), módulos `U1–U3` y `U6` sobre `espadines hembra`, `U4` (`MPU6050 GY-521`) y `J5`/`J6` (cabeceras `1×6` para `CJVL53L0XV2`) montados por `B.Cu` y soldados por `F.Cu`, borneras `KF301` (`J1–J4`) y **`84` vías de alambre soldado** (`Ø 1.80 mm`, taladro `0.90 mm`, anillo `0.45 mm`) listadas en [`fab/VIAS.txt`](kicad_esp32_pizero_diy2l/fab/VIAS.txt), sobre `664` segmentos de pista.
- **Exportables para planchado, taladrado y BOM ([`kicad_esp32_pizero_diy2l/fab/`](kicad_esp32_pizero_diy2l/fab/))**: [`B_Cu_toner_transfer.pdf`](kicad_esp32_pizero_diy2l/fab/B_Cu_toner_transfer.pdf) / [`.svg`](kicad_esp32_pizero_diy2l/fab/B_Cu_toner_transfer.svg), [`F_Cu_toner_transfer_mirrored.pdf`](kicad_esp32_pizero_diy2l/fab/F_Cu_toner_transfer_mirrored.pdf) / [`.svg`](kicad_esp32_pizero_diy2l/fab/F_Cu_toner_transfer_mirrored.svg), [`F_Silkscreen_assembly.pdf`](kicad_esp32_pizero_diy2l/fab/F_Silkscreen_assembly.pdf) / [`B_Silkscreen_assembly.pdf`](kicad_esp32_pizero_diy2l/fab/B_Silkscreen_assembly.pdf), [`MDF_drill_template_1_1.pdf`](kicad_esp32_pizero_diy2l/fab/MDF_drill_template_1_1.pdf), [`bom.csv`](kicad_esp32_pizero_diy2l/fab/bom.csv), [`ajv_esp32_pizero_diy2l.step`](kicad_esp32_pizero_diy2l/fab/ajv_esp32_pizero_diy2l.step), [`gerbers/`](kicad_esp32_pizero_diy2l/fab/gerbers/), reportes [`drc.rpt`](kicad_esp32_pizero_diy2l/fab/drc.rpt) / [`erc.rpt`](kicad_esp32_pizero_diy2l/fab/erc.rpt), el **cupón de prueba de grabado y registro** (`30 × 30 mm`: [`etch_test_coupon.pdf`](kicad_esp32_pizero_diy2l/fab/etch_test_coupon.pdf) / [`.svg`](kicad_esp32_pizero_diy2l/fab/etch_test_coupon.svg) en `B.Cu` sin espejar, [`etch_test_coupon_F_mirrored.pdf`](kicad_esp32_pizero_diy2l/fab/etch_test_coupon_F_mirrored.pdf) / [`.svg`](kicad_esp32_pizero_diy2l/fab/etch_test_coupon_F_mirrored.svg) y [`etch_test_coupon_legend.pdf`](kicad_esp32_pizero_diy2l/fab/etch_test_coupon_legend.pdf), esta última solo para lectura: **no** se transfiere) y vistas [`board_top.png`](kicad_esp32_pizero_diy2l/fab/board_top.png) / [`board_bottom.png`](kicad_esp32_pizero_diy2l/fab/board_bottom.png).
- **Especificación BOM del Fusible Principal (`F1`)**:

  | Ref. | Componente y N.º de Parte Exacto | Ubicación Eléctrica | Footprint y Taladrado PCB | Notas de Compra y Montaje |
  |---|---|---|---|---|
  | **`F1`** | Fusible de vidrio **`5 × 20 mm`**, **`2.5 A`**, acción rápida (**`F`**), **`250 V`** — **Littelfuse `021702.5MXP`** *(serie `217`; **NO** `02172.50MXP`)* | Entre el interruptor general (**`VBAT_SW`**) y el riel de motores/buck (**`VM`**), protegiendo el pack **`2S 18650`** (`7.4 V` nominal, `8.4 V` máx.) | `AJV_Fuse_5x20mm_P17_78` (`ajv_diy2l_lib`): pads de **`2.8 mm`**, taladro **`1.2–1.3 mm`** (`1.3 mm` en el footprint), separación entre centros **`17.78 mm`** | Comprar portafusibles/clips para PCB de **`5 × 20 mm`** y **confirmar que su separación de pines coincida con `17.78 mm` antes de taladrar**. Las fuentes consultadas indican `250 V AC` y `35 A` de poder de corte; no se halló un valor DC explícito, pero `8.4 V` está muy por debajo. |

#### Plano DGND guardado y exportado en ambas caras

El soporte comprado por el usuario es una **placa cobreada de DOBLE CARA de `100 × 150 mm`**, con cobre en `F.Cu` y `B.Cu`, no una placa de una sola cara. Antes de generar cualquier Gerber, hoja de tóner, STEP o render, `scripts/export_fab.py` ejecuta `kicad-cli pcb drc --refill-zones --save-board -o fab/drc.rpt ajv_esp32_pizero_diy2l.kicad_pcb` y aborta si el comando falla. Así, el plano **DGND SÍ se exporta relleno** desde el archivo guardado, no solo desde un relleno temporal en memoria.

**Aclaración de los resultados DRC/zonas de esta sección:** definir las zonas o pasar DRC con `--refill-zones` no prueba que el cobre esté guardado ni exportado. Antes de esta corrección había `0 filled_polygon`; una copia sin rellenar daba `8` infracciones `via_dangling` y `7` pads sin conectar, aunque DRC con relleno en memoria pasaba. Los resultados de cero infracciones se deben comprobar también sobre una copia del archivo guardado **sin `--refill-zones`**. Las dos zonas conservan `island_removal_mode 0`, que en KiCad 10 corresponde a **eliminar siempre las islas aisladas**; no se ha cambiado el ruteo para obtener el relleno.

#### Resultado del perfil A y reducción de vías (`100.0 × 150.0 mm`, Face-Down)

**Resultado:** la placa cierra con `0` infracciones ERC, `0` infracciones DRC, `0` pads sin conectar y `0` errores de huella. Pasar del perfil `BASE` (pistas `0.80 / 0.60 mm`, vía `Ø 2.20 mm`) al perfil **A** bajó las vías de alambre de `107` a **`84`** (`83` antes de retirar los agujeros M2.5 de la Pi), pero **no** se alcanzó el objetivo de `≤ 35` vías (`84` frente a `35`): es un aviso informativo (*advisory*) de `audit_norms_diy2l.py`, no un fallo. Cada vía sigue siendo un alambre soldado a mano.

| Comprobación (parámetros por defecto) | Resultado |
|---|---|
| ERC (`kicad-cli sch erc`) | `0` infracciones |
| DRC (`--schematic-parity --refill-zones`) | `0` infracciones, `0` pads sin conectar, `0` errores de huella |
| DRC sobre copia guardada, sin `--refill-zones` | `0` infracciones, `0` pads sin conectar, `0 via_dangling`; comprueba que el plano está persistido, no solo rellenado en memoria |
| Vías de alambre (total) | `84`: `/DGND` `19`, potencia `23`, señal `42` (`26` redes, `664` segmentos de pista) |
| Cadenas UART (límite `45 mm`) | `39.6 mm` (`ESP TX → R9 → Pi RX`) y `37.6 mm` (`Pi TX → R8 → ESP RX`) |
| `audit_norms_diy2l.py` | `28` comprobaciones, `0` fallos (`vías ≤ 35` es solo aviso) |
| `check_geometry_diy2l.py` | `10` comprobaciones, `0` fallos; separación mínima real cobre-cobre `0.476 mm` (umbral `≥ 0.40 mm`) |
| `test_diy_rules.py` | `7/7` |
| `test_export_fab.py` | `4/4`: relleno guardado antes de exportar, aborto ante fallo y contorno MDF conservado tras guardar con KiCad |
| `test_export_pipeline_regression.py` | `2/2`: sondeos independientes de códigos de salida, conservación del archivo ante fallos y contorno de 4 líneas/4 arcos |
| `test_registration_marks.py` | `2/2`: 4 marcas dentro del contorno y simetría de las hojas espejadas; el redondeo de página deja `0.0002 mm` respecto a la reflexión nominal de `100 mm` |
| Tiempo de enrutado | `39.8 s` |

Redes con más vías: `/DGND` `19`, `+3V3` `6`, `/I2C0_SCL` `5`, `+5V` `4`, `/MOT_AIN2` `4`, `/MOT_AO2` `4`, `/MOT_STBY` `4`; las demás llevan `3` o menos.

##### Perfiles de reglas y experimentos de enrutado

El perfil por defecto es `A` (`DEFAULT_PROFILE='A'`); se cambia con la variable de entorno `DIY_PROFILE=BASE|A|B|C`. Distancia vía-carcasa de plástico: `1.30 mm` (auditoría) / `1.35 mm` (enrutador). Con la grilla de `0.254 mm`, el paso del perfil A es de `4` celdas (`0.52 mm` reales) frente a `6` celdas del perfil `BASE`.

Se probaron `via_cost ∈ {65, 95, 120, 150}` × `fmult ∈ {1.15, 1.3, 1.45, 1.7}`, `PF_REPAIR ∈ {0, 120}` y `DGND_EXPLICIT ∈ {0, 1}` (perfil A, `100 × 150 mm`):

| Variante | Resultado | Adoptada |
|---|---|---|
| `via_cost=95`, `fmult=1.15`, `PF_REPAIR=120`, `DGND_EXPLICIT=1` | Pasa todos los filtros estrictos: `84` vías (`83` en la prueba histórica previa a retirar los agujeros M2.5) | **Sí** (valores por defecto de `route_diy2l.py`) |
| Otras combinaciones de `via_cost` × `fmult` o `PF_REPAIR=0` | Fallan por `1–2` infracciones DRC, UART `> 45 mm` (hasta `65.9 mm`), conflictos residuales o esquinas agudas | No |
| `via_cost` alto | Baja a `69–73` vías, pero deja defectos de DRC o de conectividad | No |
| `DGND_EXPLICIT=0` (cobre primero) | `DGND` queda desconectada (`dgnd_ok` falso, pads sin conectar) en las dos pruebas hechas (`via_cost` `65` y `120`) | No |

##### ADVERTENCIA: registro interno con pines, sin agujeros M2.5 (no probado físicamente)

Con vía `Ø 1.80 mm` y taladro `0.90 mm` el anillo anular es de solo `0.45 mm`. Una desalineación manual típica entre las dos caras de `0.2–0.3 mm` más una deriva del taladro de `~0.1 mm` deja unos `0.05 mm` de anillo útil; con `Ø 2.20 mm` quedaban unos `0.25 mm`. **Estas cifras son una estimación del autor, no una medición.**

- **Marcas internas:** las hojas `B_Cu_toner_transfer` y `F_Cu_toner_transfer_mirrored` (PDF y SVG) llevan ahora **4 marcas dentro del contorno**, en los centros de los agujeros M3 `H1–H4`: una cruz de `±2 mm` y un punto de taladro piloto de `1.0 mm`. Los centros locales son `(13,26)`, `(87,26)`, `(13,132)` y `(87,132)` mm, con separación `74 × 106 mm`; son las únicas referencias de registro de las hojas y quedan dentro del cobre de `100 × 150 mm`.
- **Procedimiento propuesto, NO probado físicamente:** (1) imprimir [`MDF_drill_template_1_1.pdf`](kicad_esp32_pizero_diy2l/fab/MDF_drill_template_1_1.pdf) a escala `1:1`; (2) sobre el cobre virgen, marcar y taladrar un piloto de `Ø 1.0 mm` en los 4 centros usando esa plantilla; (3) transferir la primera cara; (4) alinear la segunda hoja con al menos 2 pines o brocas de `1.0 mm` en centros opuestos, o con los 4; (5) transferir la segunda cara; (6) grabar; (7) **solo después del grabado**, ampliar los pilotos a `Ø 3.2 mm` para los pernos M3. Los pilotos coinciden con los centros finales, de modo que la ampliación no cambia el registro.
- **Verificación física obligatoria:** el resultado de tóner y ácido **todavía NO está verificado**. Imprimir, transferir y grabar `etch_test_coupon` por **ambas caras**, registrar las hojas, taladrar y medir que los `9` anillos de vía quedan completos. Solo entonces se puede aceptar el uso de vías `Ø 1.80 mm` con anillo `0.45 mm`. El cupón incluye sus propias `2` cruces de registro; no se debe confundir con las marcas internas de la placa.
- Sin un registro fiable, **no** usar `Ø 1.80 mm`. Alternativa documentada: `Ø 2.0 / 0.9 mm` (perfil **B**, pistas `0.70 / 0.50 mm`, `DIY_PROFILE=B`), definida en `diy_rules.py` pero **no enrutada ni validada** en este trabajo (requeriría `python3 scripts/gen_lib.py`, exportar la netlist y volver a enrutar).

##### Reproducir (desde `hardware/electronics/kicad_esp32_pizero_diy2l/`)

```bash
python3 scripts/gen_lib.py
kicad-cli sch export netlist --format kicadsexpr -o "$CLAUDE_JOB_DIR/diy.net" ajv_esp32_pizero_diy2l.kicad_sch   # place_pcb.py y pcbparse leen $CLAUDE_JOB_DIR/diy.net
gcc -O2 -shared -fPIC scripts/astar.c -o scripts/_astar.so
python3 scripts/route_diy2l.py            # por defecto: tlimit=240 via_cost=95 fmult=1.15, PF_REPAIR=120, DGND_EXPLICIT=1
kicad-cli sch erc --severity-all --exit-code-violations ajv_esp32_pizero_diy2l.kicad_sch
kicad-cli pcb drc --severity-all --exit-code-violations --schematic-parity --refill-zones --save-board ajv_esp32_pizero_diy2l.kicad_pcb
python3 scripts/audit_norms_diy2l.py
python3 scripts/check_geometry_diy2l.py
python3 -I scripts/export_fab.py          # primero rellena/guarda DGND; después regenera fab/ y el cupón
```

#### Cableado externo de la placa DIY 2 Capas `AJV-PiZero v3.2` (todo lo que NO va soldado en la PCB)

Todas las conexiones externas se hacen en las borneras de tornillo `KF301` (`J1–J4`, paso `5.08 mm`) y en cabeceras de `2.54 mm` (`J5` y `J6` de `1×6`, `J9` de `1×7`). Los nombres de red provienen del esquemático `ajv_esp32_pizero_diy2l.kicad_sch`.

| Conector | Valor en el esquemático | Pin → Red | Qué conectar |
|---|---|---|---|
| **`J1`** (`KF301` 2P) | `2S_18650_7.4V` | `1` → `+VBAT_RAW`; `2` → `PGND` | Pack `2S 18650` (`7.4 V` nominal, `8.4 V` máx.): positivo del pack al pin `1`, negativo al pin `2`. **Comprobar la polaridad con multímetro antes de cerrar el interruptor**: la placa no incorpora protección dedicada contra polaridad inversa en la entrada del pack. |
| **`J2`** (`KF301` 2P) | `MAIN_SWITCH_5A` | `1` → `VBAT_RAW`; `2` → `VBAT_SW` | Interruptor general **en serie** entre el pack y el fusible `F1` (Littelfuse `021702.5MXP`, ver tabla BOM). Usar un interruptor de **al menos `5 A`** (los picos de arranque de los motores TT superan los `2.4 A`). Los dos pines de `J2` son los dos bornes del interruptor; no se conecta nada más a este conector. |
| **`J3`** (`KF301` 2P) | `MOTOR_L` | `1` → `MOT_AO1`; `2` → `MOT_AO2` | Motor TT **izquierdo**. Si la rueda gira al revés, intercambiar los dos cables en la bornera (no hace falta tocar el firmware). |
| **`J4`** (`KF301` 2P) | `MOTOR_R` | `1` → `MOT_BO1`; `2` → `MOT_BO2` | Motor TT **derecho**. Mismo criterio de inversión de giro que `J3`. |
| **`J5`** (`1×6`, `2.54 mm`) | `TOF_FRONT_0x30` | `1` → `+3V3`; `2` → `DGND`; `3` → `I2C0_SCL`; `4` → `I2C0_SDA`; `5` → sin conectar; `6` → `TOF_XSHUT_FRONT` | `CJVL53L0XV2` (`VL53L0X`) **frontal** (dirección `0x30` tras la secuencia `XSHUT`), montado por `B.Cu` y soldado por `F.Cu`. Cable `1:1` a `VIN/VCC`, `GND`, `SCL`, `SDA`, `GPIO1` (sin usar) y `XSHUT` del módulo; alimentar el módulo a `3.3 V`. |
| **`J6`** (`1×6`, `2.54 mm`) | `TOF_REAR_0x29` | `1` → `+3V3`; `2` → `DGND`; `3` → `I2C0_SCL`; `4` → `I2C0_SDA`; `5` → sin conectar; `6` → `TOF_XSHUT_REAR` | `CJVL53L0XV2` (`VL53L0X`) **trasero** (dirección `0x29`). Mismo orden de pines que `J5`; solo cambia la línea `XSHUT`. |
| **`J9`** (`1×7`, `2.54 mm`) | `EXPANSION_GPIO` | `1` → `+3V3`; `2` → `DGND`; `3` → `EXP_GPIO13`; `4` → `EXP_GPIO36_VP`; `5` → `PI_GPIO17`; `6` → `PI_GPIO27`; `7` → `PI_GPIO22` | Expansión opcional. `EXP_GPIO13` y `EXP_GPIO36_VP` son del ESP32 (`GPIO36` es solo entrada); `PI_GPIO17/27/22` son `GPIO` de la Raspberry Pi. Todas son lógica de `3.3 V`: **nunca** aplicar `5 V` a estos pines. |

**Orden recomendado de puesta en marcha**: (1) montar y soldar la placa con el interruptor **abierto**; (2) conectar motores (`J3`, `J4`) y sensores (`J5`, `J6`); (3) conectar el pack en `J1` verificando polaridad; (4) cerrar el interruptor de `J2`.

##### Montaje de la Raspberry Pi Zero 2 W (`U6`) en modo **Face-Down**

- **Concepto**: se suelda una cabecera **macho `2×20`** (`2.54 mm`) por la cara **superior** de la Pi Zero 2 W; después la Pi se **voltea** y se enchufa en una cabecera **hembra `2×20`** de la placa (altura `8.5 mm`). La Pi queda boca abajo, con los conectores `mini-HDMI`, `micro-USB` y la ranura de la cámara apuntando hacia la PCB.
- **Fijación mecánica**: la placa **ya NO tiene los 4 agujeros M2.5** de la Pi. El módulo queda sujeto **solo por la cabecera hembra `2×20`**, sin apoyos en el extremo libre: es un voladizo sensible a vibración y a esfuerzos laterales. El usuario aceptó este compromiso mecánico. Como mitigación **no verificada**, puede añadirse un tope o una cinta de espuma entre la Pi y la PCB; no se ha diseñado ni medido ninguna sujeción adicional, y la cabecera no debe usarse como único elemento de soporte en un entorno de vibración fuerte.
- **Referencias de serigrafía**: `PIN 1 (3V3)` marca el extremo de la cabecera donde está el pin `1` de la Pi (junto al lado `microSD`); `PIN 2 (+5V)` marca la fila contigua. La serigrafía también indica `microSD` y `CSI CAM` en los extremos correspondientes. La huella `AJV_RPi_Zero_2W_FaceDown_2P54` es la imagen **espejo en X** de la versión Face-Up: pin `1` en `(+24.13, -10.16)`, pin `2` en `(+24.13, -12.70)`, pin `39` en `(-24.13, -10.16)`, pin `40` en `(-24.13, -12.70)` (coordenadas relativas al centro del componente).
- **Alimentación de la Pi**: llega por los pines `2` y `4` de la cabecera (red `+5V`, del buck `U3`). **ADVERTENCIA: no conectar un cargador ni un cable al `micro-USB PWR_IN` de la Pi mientras la placa esté alimentada por el pack**; dos fuentes de `5 V` en paralelo pueden dañar la Pi o el buck. Para programar la Pi por USB, retirar antes el pack o desenchufar la Pi de la cabecera.
- **Pines de la cabecera usados**: `2`, `4` (`+5V`); `6`, `9`, `14`, `20`, `25`, `30`, `34`, `39` (`DGND`); `8` (`PI_UART_TX`), `10` (`PI_UART_RX`); `11`, `13`, `15` (`PI_GPIO17`, `PI_GPIO27`, `PI_GPIO22`, hacia `J9`). El pin `1` (`3V3` de la Pi) queda **sin conectar** a propósito.
- **Cámara CSI-2**: la ranura `CSI` de la Pi queda en el extremo opuesto a la `microSD`. Al estar la Pi boca abajo, el cable plano sale hacia el borde de la placa; hay que dejarlo describir una curva suave (radio ≥ `5 mm`) sin plegarlo sobre los pines de `J9` ni sobre los conectores altos. La `microSD` debe quedar accesible por el extremo de la placa.
- **Altura libre**: no soldar ni colocar componentes altos (condensadores electrolíticos, `J9` con cables) bajo la huella de la Pi; los conectores de la Pi cuelgan hacia la PCB y necesitan holgura (ver zonas de exclusión de vías en `scripts/route_diy2l.py`).

---

## 5. Presupuesto de Potencia y Autonomía (`2S 18650 @ 2000 mAh`)

- **Capacidad del Pack Evaluado:** `2x 18650` de $3.7\text{ V}$ a $2000\text{ mAh}$ en serie (`2S` = $7.4\text{ V}$ nominal, $14.80\text{ Wh}$ nominales / $13.02\text{ Wh}$ útiles al $88\%$ DoD, celdas de descarga continua $\ge 5\text{ A}$).
- **Variante `AJV v2.0` (`ESP32-S3` Standalone + Dual OLED + `INMP441`)**:
  - Consumo total medio (lógica $1.03\text{ W}$ + motores en crucero $3.20\text{ W}$): $\sim 4.40\text{ W}$ ($\sim 0.59\text{ A}$ en batería `2S`) $\rightarrow$ **$\sim 178\text{ minutos}$ ($2.96\text{ horas}$)**.
- **Variante `AJV-PiZero v3.1` (`DOIT ESP32 30P` + `RPi Zero 2 W` + Cámara CSI-2 Fija + ToF Frontal/Trasero + `1x OLED` + `INMP441`)**:
  - La pantalla OLED única (`0x3C`, $\sim 0.065\text{ W}$) y el micrófono `INMP441` ($\sim 0.005\text{ W}$) suman apenas **$0.07\text{ W}$ (< $1\%$ del consumo total)**.
  - Consumo total medio (Pi Zero 2 W con inferencia NCNN + cámara $2.50\text{ W}$ + ESP32 sin Wi-Fi $0.40\text{ W}$ + sensores/OLED/Mic $0.21\text{ W}$ convertidos a $\eta = 86\% \rightarrow 3.62\text{ W}$ en batería, más $3.20\text{ W}$ motrices): **$6.82\text{ W}$ ($\sim 0.92\text{ A}$ medios en `2S`, picos transitorios $\sim 2.40\text{ A}$ con fusible `F1` de $2.5\text{ A}$)** $\rightarrow$ **$\sim 115\text{ minutos}$ ($1.91\text{ horas}$)** de autonomía continua.
