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

## 4. Archivos de Diseño KiCad (`hardware/electronics/kicad/`)

- [`ajv_robot_2wd.kicad_pro`](kicad/ajv_robot_2wd.kicad_pro): Proyecto KiCad 10 con clases de red (`Default` $0.25\text{ mm}$, `Power_3V3` $0.50\text{ mm}$, `Power_HighCurrent` $0.80\text{ mm}$).
- [`ajv_robot_2wd.kicad_sch`](kicad/ajv_robot_2wd.kicad_sch): Esquemático completo verificado con **0 errores y 0 advertencias ERC**.
- [`ajv_robot_2wd.kicad_pcb`](kicad/ajv_robot_2wd.kicad_pcb): PCB 2 capas de **$90.0 \times 150.0\text{ mm}$** con ruteo a $45^\circ$, taladros M3 en $(18,\pm 37)\text{ mm}$ y $(124,\pm 37)\text{ mm}$ alineados al chasis MDF, verificado con **0 errores DRC y 0 redes sin conectar**.
- [`ajv_robot_2wd.step`](kicad/ajv_robot_2wd.step), [`ajv_robot_2wd_bom.csv`](kicad/ajv_robot_2wd_bom.csv) y [`gerbers/`](kicad/gerbers/): Exportables mecánicos 3D, lista de materiales y archivos de fabricación RS-274X + Excellon.

---

## 5. Presupuesto de Potencia y Autonomía

- **Capacidad de Batería:** Pack `2S 18650` = $7.4\text{ V nominal}$ ($8.4\text{ V}$ plena carga), $2200\text{ mAh}$ ($16.28\text{ Wh}$).
- **Consumo Promedio Estimado:**
  - `ESP32-S3` + sensores (`MPU6050` + `2x VL53L0X`) + `2x SSD1306` + `INMP441` + `2x TT` en crucero: $\sim 430\text{ mA}$ promedio.
  - Autonomía teórica continua: $\frac{2200\text{ mAh}}{430\text{ mA}} \approx 5.1\text{ horas}$.
- **Seguridad:** Fusible rápido de $2.0\text{ A}$ en serie tras el interruptor principal y desacoplo electrolítico de $470\text{ }\mu\text{F}$ sobre `VM`.
