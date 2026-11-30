# Guía de Armado en Baquelita Perforada Simple Cara — `AJV-PiZero v3.1`

Esta guía adapta el diseño **`AJV-PiZero v3.1`** (`DOIT ESP32 DevKit v1 30 pines` + `Raspberry Pi Zero 2 W Face-Up` + cámara CSI-2 fija + `ToF Frontal 0° / Trasero 180°` + `1× OLED SSD1306` + micrófono `INMP441`) específicamente para soldado manual sobre **baquelita perforada de una sola cara de cobre (`9 × 15 cm`, paso `2.54 mm`)**.

> [!CAUTION]
> **Reglas críticas para baquelita simple cara (islas sin metalizado pasante)**
> 1. **Prohibido soldar módulos directo sin zócalo ni tirar de las islas:** Las islas fenólicas se despegan si superás los **`320 °C`** o calentás más de **`2.5 segundos`** por punto. Usá tiras hembra (`2.54 mm`), soldá **únicamente por la cara inferior de cobre** y fijá la **`Raspberry Pi Zero 2 W`** con **`4× tornillos/separadores M2.5`** a la baquelita para que el cable flex CSI-2 jamás arranque pads.
> 2. **Nunca hagas pistas largas de potencia solo con estaño:** Todo bus de `~7.4 V`, `5.05 V` y `GND` se arma con **alambre de cobre sólido desnudo/estañado `AWG 18` (`Ø 1.0 mm`)** tendido sobre las islas inferiores.
> 3. **Cero cruces de cobre desnudo abajo:** La cara inferior lleva solo buses de potencia sin cruzarse entre sí. Todos los cables de señal (`I2C`, `UART2`, `I2S`, `TB6612`) y el puente `SW_GND` van con **cable aislado `AWG 24–26` por la cara superior** de componentes.

---

## 1. Arquitectura de Estrella de Tierra (`GND_STAR`) y Distribución `~7.4 V` (`2S 18650`)

Cuando alimentás motores TT y una `Raspberry Pi Zero 2 W` desde `2× baterías 18650 3.7 V 2000 mAh` en serie (`6.0 V – 8.4 V`, `~7.4 V` nominales) sobre una baquelita sin plano de masa continuo, un cableado en cadena genera rebotes de masa (`20 kHz` PWM) y caídas de tensión capaces de reiniciar la Pi o bloquear el bus `I2C`.

### A. Tres Ramas de Tierra en Estrella (SIN lazos ni mezcla)
El nodo maestro **`GND_STAR`** nace físicamente en el negativo de la bornera de batería **`J1:2 (C06, R24)`** bajando a **`(C06, R26–R27)`**:
1. **Rama 1 — `PGND` Motores (`AWG 18` desnudo abajo, `R27`):** Va directo `J1:2 (C06, R27) -> C1- (C22, R27) -> C7- (C33, R27) -> U2:3 (C36, R27->R21) -> U2:8 (C41, R27->R21)`. Los picos de `2.4 A` retornan directo al negativo de batería sin tocar la lógica.
2. **Rama 2 — `SW_GND` Regulador Buck (`AWG 18`):** Sale de `GND_STAR (C06, R26)` mediante **puente aislado `AWG 18` por arriba** bordeando el portafusible (`C06,R26 -> C03,R26 -> C03,R22 -> C21,R22 -> C23,R19`), y sigue abajo por `R20`: `C_HOLD- (C23, R19) -> U3:2 IN- (C24, R20) -> C2- (C25, R20) -> U3:4 OUT- (C31, R20) -> C3- (C32, R20)`.
3. **Rama 3 — `DGND` Lógica y Sensores (nace EXCLUSIVAMENTE en `C3- (C32, R20)`):** Sube por el perímetro libre (`C33,R14 -> C46,R14 -> C46,R00 -> C00,R00`) alimentando desde arriba todas las tierras de **`U6` RPi Zero 2 W**, **`U1` DOIT ESP32 (`pines 14 y 29`)**, `U4` (`MPU6050`), `U5` (`INMP441` + `L/R`), `J5/J6` (`ToF`), `J7` (`OLED`) y `R6/C8`. **Nunca puentees `U2 PGND (C36/C41, R21)` con `DGND (C41, R15)` fuera de la estrella.**

### B. Dos Ramas de `~7.4 V` + Protección Anti-Brownout (`1N5822` + `470 µF`)
La entrada **`J1:1 (+)` (`~7.4 V`)** pasa por el interruptor general **`J2`** (`≥ 5 A`) y el fusible rápido **`F1` (`2.5 A`)** hasta el nodo **`VM (C20, R24)`**, donde se divide en:
1. **Rama A — Potencia Motriz (`VM`, `AWG 18` abajo):** Alimenta el capacitor local **`C1` (`1000 µF / 16 V` Low-ESR en `C22, R24`)**, el cerámico **`C7` (`100 nF`)** y el pin **`U2:1 VM` (`C34, R21`)**.
2. **Rama B — Alimentación Aislada del Buck `U3` (`VIN_BUCK`):** Atraviesa el **diodo Schottky `D_ISO` (`1N5822` `3 A` de `C22,R22` a `C22,R16`)** hacia el capacitor tanque **`C_HOLD` (`470 µF / 16 V` en `C23, R16–R19`)** y **`C2` (`22 µF`)** en **`U3:1 IN+` (`C24, R15`)**. Si un arranque brusco de los motores hunde momentáneamente la batería `2S`, el diodo impide que los motores vacíen `C_HOLD`, sosteniendo la Raspberry Pi estable en `5.05 V`.
3. **Rama C — Sensor `VBAT_ADC`:** Desde `VM (C20, R22)` sube un puente aislado hacia **`R5` (`100 kΩ`)** / **`R6` (`47 kΩ`)** + **`C8` (`100 nF`)** -> **`U1 GPIO 34` (`C07, R20`)**, midiendo el voltaje real del pack antes del diodo `1N5822`.

---

## 2. Proyecto Nativo KiCad 10 Simple Cara (`kicad_esp32_pizero_baquelita/`) y Plantillas `1:1`

Además de los diagramas ilustrativos en [`perfboard_pizero/`](perfboard_pizero/), todo el diseño eléctrico-mecánico existe como **proyecto nativo KiCad 10.0.8** en [`kicad_esp32_pizero_baquelita/`](kicad_esp32_pizero_baquelita/):

- **Esquemático y PCB (`0` infracciones ERC, `0` infracciones DRC, `0` conexiones faltantes):** [`ajv_esp32_pizero_baquelita.kicad_sch`](kicad_esp32_pizero_baquelita/ajv_esp32_pizero_baquelita.kicad_sch) y [`ajv_esp32_pizero_baquelita.kicad_pcb`](kicad_esp32_pizero_baquelita/ajv_esp32_pizero_baquelita.kicad_pcb) sobre grilla exacta `2.54 mm` (`187 / 187` pads alineados, `0` planos de cobre continuos, `37 / 37` redes conectadas).
- **Aislamiento Estrella Formal en KiCad (`NetTie_2`):** `NT1` (`(C03,R27)`↔`(C04,R27)`) une exclusivamente **`PGND` ↔ `SW_GND`**, y `NT2` (`(C22,R23)`↔`(C23,R23)`) une exclusivamente **`SW_GND` ↔ `DGND`** sin lazos fuera de la estrella (`PGND`: `66` segs `B.Cu`, `SW_GND`: `18` segs `B.Cu`, `DGND`: `86` segs `B.Cu` perimetral + puentes `F.Cu`).
- **Impresión `1:1` para soldado e inspección:**
  - Cara de cobre espejada (`B.Cu`, buses `AWG 18` + `140` puentes locales): [`ajv_esp32_pizero_baquelita_B_Cu_mirror.pdf`](kicad_esp32_pizero_baquelita/ajv_esp32_pizero_baquelita_B_Cu_mirror.pdf) / [`.svg`](kicad_esp32_pizero_baquelita/ajv_esp32_pizero_baquelita_B_Cu_mirror.svg) *(imprimir al `100 %` sin escalar y apoyar debajo de la baquelita)*.
  - Cara de componentes y puentes superiores (`F.Cu`): [`ajv_esp32_pizero_baquelita_Top.pdf`](kicad_esp32_pizero_baquelita/ajv_esp32_pizero_baquelita_Top.pdf) / [`.svg`](kicad_esp32_pizero_baquelita/ajv_esp32_pizero_baquelita_Top.svg).
  - Lista de materiales KiCad (`43` ítems THT): [`ajv_esp32_pizero_baquelita_bom.csv`](kicad_esp32_pizero_baquelita/ajv_esp32_pizero_baquelita_bom.csv), modelo 3D [`ajv_esp32_pizero_baquelita.step`](kicad_esp32_pizero_baquelita/ajv_esp32_pizero_baquelita.step) y Gerbers en [`gerbers/`](kicad_esp32_pizero_baquelita/gerbers/).
  - Coordenadas clave en [`kicad_esp32_pizero_baquelita/`](kicad_esp32_pizero_baquelita/): `J1 (C00..02, R24)`, `NT1 (C03..04, R27)`, `J2 (C05..07, R24)`, `F1 (C10..17, R25)`, `C1 (C20, R24..26)`, `D2 1N5822 (C20, R15..21)`, `C2/C10 (C23, R15..21)`, `U3 MP1584EN (C26..33, R15..20)`, `NT2 (C22..23, R23)`, `U1 ESP32 (C01..15, R10/20)`, `U6 RPi Zero 2 W (C24..43, R02/03, 4× M2.5)`, `U2 TB6612 (C36..43, R15/21)`, `J3/J4 (C30..37, R25)`, `C3 220 µF (C40, R24..26)` y `U5 INMP441 (C23..28, R25)`.

| Render Superior KiCad (`Top`) | Render Inferior KiCad (`B.Cu`) |
|---|---|
| ![Render Superior KiCad Baquelita](kicad_esp32_pizero_baquelita/ajv_esp32_pizero_baquelita_top.png) | ![Render Inferior KiCad Baquelita](kicad_esp32_pizero_baquelita/ajv_esp32_pizero_baquelita_bottom.png) |

---

## 2b. Diagramas Visuales de Referencia Manual (`perfboard_pizero/`, `0` Cruces de Cobre, `179` Pines)

### Vista Superior (Cara de Componentes + Puentes Aislados `AWG 24–26`)
![Vista Superior Baquelita 9x15 cm](perfboard_pizero/perfboard_top_layout.png)

### Vista Inferior Espejada (Cara de Cobre — Buses `AWG 18` Soldados Abajo)
> [!NOTE]
> La siguiente imagen ya está **espejada horizontalmente (`C46` a la izquierda, `C00` a la derecha)** tal como ves la placa al darla vuelta para apoyar el soldador.

![Vista Inferior Espejada Cobre Baquelita](perfboard_pizero/perfboard_bottom_busbars.png)

---

## 3. Mapa de Coordenadas `(Columna, Fila)` en Grilla `2.54 mm` (`C00–C47` × `R00–R27`)

Todos los componentes y lista de compras 100% *Through-Hole* están detallados en [`ajv_esp32_pizero_perfboard_bom.csv`](perfboard_pizero/ajv_esp32_pizero_perfboard_bom.csv).

| Ref | Descripción | Ubicación `(Col, Fila)` | Notas Clave en Baquelita |
|---|---|---|---|
| **U1** | `DOIT ESP32 DevKit v1 (30P)` | `C04..C18`, `R10` (`16..30`) y `R20` (`1..15`) | Antena hacia izquierda (`C00..C03` sin cobre); USB hacia derecha. Conectar **ambos** GND (`C17,R10` y `C17,R20`). |
| **U6** | `Raspberry Pi Zero 2 W (2×20)` | `C25..C44`, `R02` (pares) y `R03` (impares) | `Face-Up`, flex CSI-2 hacia la derecha (`C47`). Fijar con **`4× M2.5`** en `(23,2), (46,2), (23,11), (46,11)`. Bridgear **`5V` (`C25,R02` + `C26,R02`)** y mínimo `5× GND`. |
| **U3** | `Buck MP1584EN (5.05 V)` | `IN+(24,15)`, `IN-(24,20)`, `OUT+(31,15)`, `OUT-(31,20)` | Montar elevado `4–5 mm` sobre 4 pines rígidos `AWG 20` para despejar `C_HOLD`. **Calibrar a `5.05 V` ANTES de soldar / enchufar ESP32 y Pi.** |
| **U2** | `TB6612FNG` Motor Driver | `C34..C41`, `R15` (`9..16`) y `R21` (`1..8`) | Pines `3, 8 (PGND)` en `(36,21)` y `(41,21)` bajan directo al bus `PGND R27`. Pin `16 (LGND)` en `(41,15)` va a `DGND`. |
| **J1 / J2** | `2S 18650 Bat` / `Switch` (`KF301`) | `J1`: `(4,24)+` `(6,24)-`; `J2`: `(9,24)` `(11,24)` | Usar borneras `5.08 mm` ancladas directo al alambre `AWG 18` inferior. |
| **F1** | Portafusible `5×20 mm` (`2.5 A`) | `(13,24)` a `(20,24)` | Libre de cables por arriba para cambiar fusible rápido. |
| **D_ISO / C_HOLD** | `1N5822` + `470 µF / 16 V` | `D_ISO`: `(22,22)A -> (22,16)K`; `C_HOLD`: `(23,16)+ (23,19)-` | Banda cátodo del `1N5822` apuntando hacia `R16` (`C_HOLD+` y `U3:IN+`). |
| **C1 / C3** | `1000 µF` (`VM`) / `220 µF` (`+5V`) | `C1`: `(22,24)+ (22,26)-`; `C3`: `(32,15)+ (32,20)-` | `C3- (C32, R20)` es el **punto de origen único** del bus lógico `DGND`. |
| **J3 / J4** | `MOTOR_L` / `MOTOR_R` (`KF301`) | `J3`: `(36,24)` `(38,24)`; `J4`: `(40,24)` `(42,24)` | Directamente debajo de `AO1..BO1` (`U2`); `VM` pasa por encima en `R22` sin cruzarlos. |
| **U4** | `MPU6050 (GY-521)` | `C18, R01..R08` (`VCC=R01..INT=R08`) | `AD0` (`R07`) y `GND` (`R02`) a `DGND`. |
| **R5 / R6 / C8** | Divisor `VBAT_ADC` | `R5 (100k)`: `(5,3)-(5,7)`; `R6 (47k)`: `(6,7)-(6,3)`; `C8`: `(7,7)-(7,3)` | Punto medio en `R07` (`C05..C07`) hacia `U1:GPIO34 (C07, R20)`. |
| **R8 / R9** | Resistencias `330 Ω` (`UART2`) | `R8`: `(11,5)-(14,5)`; `R9`: `(11,6)-(14,6)` | Protegen `ESP32 GPIO16/17` ↔ `RPi TXD0/RXD0`. |
| **J6 / J5 / J7** | `ToF_RER` / `ToF_FRT` / `OLED` | `J6`: `(1,2..6)`; `J7`: `(47,14..17)`; `J5`: `(47,19..23)` | Pull-ups `R1–R4 (4.7 kΩ)` en `C43..C45, R15..R18`. |
| **U5 / C9 / D1** | `INMP441` + `100 nF` + LED `3V3` | `U5`: `(44,19..24)`; `C9`: `(45..46,25)`; `R7/D1`: `(43..47,26..27)` | Pin `L/R` (`U5:4` en `44,22`) soldado junto a `U5:5 GND` (`DGND`). |
| **J9** | Header Expansión `1×7` | `C09..C15, R02` | `3V3, DGND, G13, G36, PI_G17, PI_G27, PI_G22`. |

---

## 4. Secuencia Segura de Soldadura y Prueba en Vacío (OBLIGATORIA)

1. **Presentación mecánica:** Colocá la baquelita `9 × 15 cm` sobre la base MDF y marcá los 4 taladros `M3` de esquina (`(18, ±37)` y `(124, ±37) mm`). Perforá los `4× M2.5` para la `RPi Zero 2 W` y montá las borneras `KF301` (`J1–J4`), el portafusible `F1` y los zócalos hembra **sin enchufar todavía ni el ESP32 ni la Raspberry Pi**.
2. **Buses inferiores `AWG 18` (Estrella `GND_STAR` + `~7.4 V` + `+5 V`):** Pre-estañá tramos rectos de cobre desnudo `AWG 18`, apoyalos en la cara inferior siguiendo exactamente [`perfboard_bottom_busbars.png`](perfboard_pizero/perfboard_bottom_busbars.png) y soldá pad por pad rápido (`< 2.5 s`). Soldá el puente aislado superior `SW_GND` (`(6,26) -> (23,19)`).
3. **Verificación en frío (sin batería):** Con multímetro en continuidad / `Ω`:
   - Confirmá **circuito abierto / `> 10 kΩ`** entre `VBAT_RAW / VM` y `GND_STAR`, entre `VIN_BUCK` y `SW_GND`, y entre `+5V` y `DGND`.
   - Confirmá **baja resistencia (`< 0.2 Ω`)** entre `U2:3,8` y `J1:2`, y **`> 0 Ω` real sin lazo directo** si quisieras verificar la rama única por `GND_STAR`.
4. **Calibración del Buck `MP1584EN` ANTES de insertar las placas:**
   - Conectá temporalmente las `2× 18650` en `J1` (con `J2` en ON y fusible `2.5 A` puesto).
   - Medí en **`C1` (`~7.4 V` nominal)** y en **`C_HOLD` (`~7.0 V` tras `1N5822`)**.
   - Ajustá el potenciómetro multitarea de `U3` hasta leer **`5.05 V` exactos** entre **`U6:Pin 2` (`C25,R02`)** y **`U6:Pin 6` (`C27,R02`)**. Apagá `J2` y descargá capacitores.
5. **Puentes de señal superiores y prueba final:** Cableá `AWG 24–26` aislados por arriba (`I2C0`, `I2C1`, `UART2`, `I2S`, `TB6612`, `+3V3`), verificá con multímetro que `+3V3` no esté en corto con `DGND`, recién ahí insertá `DOIT ESP32`, `TB6612FNG` y `RPi Zero 2 W` (con separadores `M2.5`), y encendé.
