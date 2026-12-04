# Firmware Dual-ESP32 (`DOIT ESP32` + `ESP32-S3-DevKitC-1`)

El sistema funciona exclusivamente con **dos microcontroladores ESP32** comunicados a `115200 baud` mediante los `4` cables Dupont de `J_BUS` (`kicad_esp32_pizero_baquelita`):

| Placa | Sketch para Arduino IDE | Hardware conectado según esquemático |
|---|---|---|
| **`U1`** (`DOIT ESP32 DevKit v1`, soldado en baquelita) | [`u1_baquelita/u1_baquelita.ino`](u1_baquelita/u1_baquelita.ino) | `TB6612FNG` (`J3/J4`), `I2C0` (`GPIO21/22`: `MPU6050 0x68`, `VL53L0X` Frontal `0x30` en `J5`/`XSHUT GPIO32`, Trasero `0x29` en `J6`/`XSHUT GPIO33`), divisor `VBAT` (`GPIO34`), puente `UART2` (`GPIO16/17`). |
| **`U_S3`** (`ESP32-S3-DevKitC-1`, conectado por `J_BUS`) | [`u_s3_tinyml/u_s3_tinyml.ino`](u_s3_tinyml/u_s3_tinyml.ino) | Red Wi-Fi SoftAP **`AJV_ROBOT_TINYML`** (`192.168.4.1`) para rutas desde el teléfono, inferencia **TinyML INT8** (`20 Hz`) y puente `UART1` (`TX1=GPIO17`, `RX1=GPIO18`). |

---

## Cambios realizados respecto al diseño anterior

- **Eliminación total de periféricos no presentes en la baquelita:** se removieron los drivers `audio_manager.*` (micrófono `INMP441`), `display_manager.*` (`OLED SSD1306`), `servo_pan_manager.*` (`SG90`) y toda referencia/telemetría de Raspberry Pi Zero 2 W (`PiSerial`, `Mic: %`, `Pi: IDLE`).
- **Corrección de lectura basura en `VL53L0X` (`9436/39322 mm`):** `sensor_manager.cpp` ahora valida `_tofFrontReady` / `_tofRearReady`, inicializa en cero la estructura `VL53L0X_RangingMeasurementData_t` antes de cada lectura y verifica el código `VL53L0X_Error` (mostrando `ERR` en `[TELEM]` si algún sensor no respondió por `I2C0` e imprimiendo el escaneo de direcciones `0x08..0x77` al arrancar).
- **Protocolo unificado `U1 <-> U_S3`:**
  - `U1 -> U_S3` (`20 Hz` cada `50 ms`): `TEL:<front_mm>,<rear_mm>,<hdg_deg>,<vbat_v>,<state>\n`
  - `U_S3 -> U1`: `CMD:RESET_HDG`, `CMD:START`, `CMD:STOP`, `CMD:ESTOP` y `$TINYML,<lin_pwm>,<steer_pwm>,<act>\n`
- **Telemetría serie USB limpia en `U1` (`115200 baud`):**
  ```text
  [TELEM] State: STOP       | Hdg:    0.0 deg | ToF F/R:  642/1205 mm | VBat: 8.20V (89%) | S3: IDLE
  ```

---

## Cómo subir ambos firmwares desde Arduino IDE

### 1. Requisitos previos (una sola vez)
1. En `Archivo -> Preferencias` agregá la URL de Expressif:
   `https://espressif.github.io/arduino-esp32/package_esp32_index.json`
2. En **Gestor de Tarjetas** (`Herramientas -> Placa -> Gestor de tarjetas`) instalá **`esp32` by Espressif Systems**.
3. En **Gestor de Bibliotecas** (`Herramientas -> Administrar Bibliotecas`) instalá **`Adafruit_VL53L0X`** (aceptar dependencias si lo pide). No hace falta instalar librerías de pantalla ni nada externo para el ESP32-S3.

### 2. Seguridad eléctrica antes de conectar USB
- Poné el interruptor **`SW1` en OFF** en la baquelita.
- Para flashear **`U_S3` (`ESP32-S3-DevKitC-1`)**, desconectá al menos el cable **`+5V` (`J_BUS` Pin 2 -> ESP32-S3 Pin 21)** para evitar retroalimentación desde el USB hacia el riel `VIN`.

### 3. Subir a `U1` (`DOIT ESP32 DevKit v1`)
1. `Archivo -> Abrir...` -> `software/firmware/u1_baquelita/u1_baquelita.ino`
2. `Herramientas -> Placa` -> **`DOIT ESP32 DEVKIT V1`**
3. Elegí el `Puerto` y hacé clic en **Subir** (`Ctrl+U`) (mantené presionado `BOOT` si queda en `Connecting...`).

### 4. Subir a `U_S3` (`ESP32-S3-DevKitC-1`)
1. `Archivo -> Abrir...` -> `software/firmware/u_s3_tinyml/u_s3_tinyml.ino`
2. `Herramientas`:
   - **Placa:** **`ESP32S3 Dev Module`**
   - **USB CDC On Boot:** **`Enabled`** si enchufaste al puerto **`USB`** (`Disabled` si usás el puerto **`UART`**)
3. Elegí el `Puerto` y hacé clic en **Subir** (`Ctrl+U`).

---

## Conexión `J_BUS` y Uso con Teléfono

Reconectá los 4 cables Dupont antes de encender `SW1`:

| `J_BUS` (baquelita) | Señal | `U1` (`DOIT ESP32`) | `U_S3` (`ESP32-S3-DevKitC-1`) |
|---|---|---|---|
| **Pin 2** | `+5V` | Riel `VIN` (`U3`) | **Pin 21 (`5V`)** |
| **Pin 6** | `DGND` | `GND` | **Pin 22 (`GND`)** |
| **Pin 8** | `S3 -> U1` | `GPIO16` (`RX2` vía `R8 330Ω`) | **Pin 10 (`GPIO17`, `TX1`)** |
| **Pin 10** | `U1 -> S3` | `GPIO17` (`TX2` vía `R9 330Ω`) | **Pin 11 (`GPIO18`, `RX1`)** |

1. Encendé `SW1` (el Monitor Serie de `U1` mostrará qué direcciones respondieron en `I2C0`: `0x29`, `0x30`, `0x68`).
2. Conectá el teléfono al Wi-Fi **`AJV_ROBOT_TINYML`** (contraseña `ajv12345`) y abrí **`http://192.168.4.1/`**.
