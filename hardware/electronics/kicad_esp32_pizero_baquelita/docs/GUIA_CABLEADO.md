# Guía Rápida de Cableado — Baquelita AJV (`e5fae54`)

Referencia directa del diseño actual en `kicad_esp32_pizero_baquelita/` (`28` redes activas, `30` footprints en PCB sobre grilla estricta de `2.54 mm`, `197` tramos `B.Cu` + `67` cables `F.Cu`).

## Archivos Visuales en esta Carpeta
- [`wiring_diagram.html`](wiring_diagram.html): Diagrama lógico interactivo de bloques y buses (`archify`).
- [`baquelita_wiring_bottom_mirror.png`](baquelita_wiring_bottom_mirror.png) ([`.svg`](baquelita_wiring_bottom_mirror.svg)): **Cara inferior espejada (`B.Cu`)** con código de colores — lo que se suelda directo por abajo sin cables.
- [`baquelita_wiring_top.png`](baquelita_wiring_top.png) ([`.svg`](baquelita_wiring_top.svg)): **Cara superior (`F.Cu`)** — los cables aislados superiores + los `4` Dupont desde `J_BUS` hacia el `ESP32-S3-DevKitC-1`.

---

## 1. Alimentación y Estrella de Tierra (Sin Fusible `F1`)

> **Precaución:** Al no usar `F1`, verificá con multímetro **`> 10 kΩ`** entre `VM`–`PGND`, `VIN_BUCK`–`SW_GND`, `+5V`–`DGND` y `+3V3`–`DGND` antes de insertar las baterías `2S 18650`.

| Red | Origen → Destinos | Notas |
|---|---|---|
| `VBAT_RAW` | `J1:1 (+)` → `J2:1` | Entrada `2S 18650` (`6.0–8.4 V`) al interruptor |
| `VM` | `J2:2` → `C1+ (1000µF)` → `U2:1 (VM)` → `D2:2 (A)` → `R5:1 (100k)` | Puente directo sin `F1` |
| `VIN_BUCK` | `D2:1 (K)` → `C10+ (470µF)` → `C2+ (22µF)` → `U3:1 (IN+)` | Alimentación aislada del buck `MP1584EN` |
| `+5V` | `U3:3 (OUT+)` → `C3+ (220µF)` → `U1:15 (VIN_5V)` → `J_BUS:2, 4` | **Calibrar `U3` a `5.05 V` antes de conectar `U1`/`U_S3`** |
| `+3V3` | `U1:30 (3V3)` → `U2:2 (VCC)` · `U4:1` · `J5:1` · `J6:1` · `R1/R2 (4.7k)` | Regulador interno `3.3 V` del `DOIT ESP32` |
| `PGND` | `J1:2 (-)` → `C1-` → `U2:3, 8` → `NT1:1` | Retorno motores |
| `SW_GND` | `NT1:2` → `C10-` → `C2-` → `U3:2, 4 (IN-/OUT-)` → `NT2:1` | Retorno buck |
| `DGND` | `NT2:2` → `C3-` → `U1:14, 29` · `U2:16` · `U4:2, 7` · `J5:2` · `J6:2` · `R6:2` · `C8:2` · `R10:2` · `J_BUS:6..39` | Tierra lógica |

---

## 2. Puente TinyML (`J_BUS` `2×20` → `ESP32-S3-DevKitC-1`, `4` Cables Dupont)

| Pin en `J_BUS` (Header `2×20` soldado) | Red | Conexión en `ESP32-S3-DevKitC-1` (`U_S3`) |
|---|---|---|
| **Pin 2** | `+5V` | **Pin 21 (`5V`)** |
| **Pin 6** | `DGND` | **Pin 22 (`GND`)** |
| **Pin 8** (viene de `R8 330Ω` ↔ `U1:25 GPIO16_RX2`) | `S3_UART_TX` | **Pin 10 (`GPIO17`, TX1)** |
| **Pin 10** (va a `R9 330Ω` ↔ `U1:24 GPIO17_TX2`) | `S3_UART_RX` | **Pin 11 (`GPIO18`, RX1)** |

---

## 3. Motores (`U1` ↔ `U2 TB6612FNG` ↔ `J3 / J4`)

| Señal | `U1 (DOIT ESP32)` | `U2 (TB6612FNG)` / Bornera |
|---|---|---|
| `MOT_PWMA` | Pin 22 (`GPIO18`) | Pin 9 (`PWMA`) |
| `MOT_AIN1` | Pin 21 (`GPIO19`) | Pin 11 (`AIN1`) |
| `MOT_AIN2` | Pin 16 (`GPIO23`) | Pin 10 (`AIN2`) |
| `MOT_STBY` | Pin 8 (`GPIO25`) + `R10 (10k)` a `DGND` | Pin 12 (`STBY`) |
| `MOT_BIN1` | Pin 9 (`GPIO26`) | Pin 13 (`BIN1`) |
| `MOT_BIN2` | Pin 10 (`GPIO27`) | Pin 14 (`BIN2`) |
| `MOT_PWMB` | Pin 23 (`GPIO5`) | Pin 15 (`PWMB`) |
| `MOT_AO1 / AO2` | — | `U2:4, 5` → `J3:1, 2 (MOTOR_L)` |
| `MOT_BO1 / BO2` | — | `U2:7, 6` → `J4:1, 2 (MOTOR_R)` |

---

## 4. Sensores (`I2C0`, `ToF XSHUT` y `VBAT_ADC`)

| Señal | `U1 (DOIT ESP32)` | Periféricos |
|---|---|---|
| `I2C0_SCL` | Pin 17 (`GPIO22`) | `U4:3 (SCL)` · `J5:3` · `J6:3` · `R2 (4.7k a +3V3)` |
| `I2C0_SDA` | Pin 20 (`GPIO21`) | `U4:4 (SDA)` · `J5:4` · `J6:4` · `R1 (4.7k a +3V3)` |
| `TOF_XSHUT_L` | Pin 6 (`GPIO32`) | `J5:5 (ToF Frontal 0x30)` |
| `TOF_XSHUT_R` | Pin 7 (`GPIO33`) | `J6:5 (ToF Trasero 0x29)` |
| `VBAT_ADC` | Pin 4 (`GPIO34`) | Punto medio `R5 (100k)` / `R6 (47k)` + `C8 (100nF)` |

> **Omitidos / sin soldar cables:** `J9`, `D1`, `R7`, `C4–C7`, `F1`, Servo, `HC-SR04`, `INMP441`, `U4:8 (INT)` y pines `11, 13, 15` de `J_BUS`.
