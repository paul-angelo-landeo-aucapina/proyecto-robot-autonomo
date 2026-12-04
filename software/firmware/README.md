# Firmware del Robot (Carga desde Arduino IDE)

El sistema corre **dos firmwares distintos** comunicados mediante los 4 cables Dupont de `J_BUS` (`UART` a `115200 baud`):

| Placa | Sketch para Arduino IDE | Rol |
|---|---|---|
| **`U1`** (`DOIT ESP32 DevKit v1`, soldado en baquelita) | [`u1_baquelita/u1_baquelita.ino`](u1_baquelita/u1_baquelita.ino) | Control en tiempo real (`50 Hz`) de `TB6612FNG`, `MPU6050`, `2x VL53L0X`, batería `GPIO34` y frenado local de seguridad. |
| **`U_S3`** (`ESP32-S3-DevKitC-1`, fuera de placa vía `J_BUS`) | [`u_s3_tinyml/u_s3_tinyml.ino`](u_s3_tinyml/u_s3_tinyml.ino) | Red Wi-Fi SoftAP (`AJV_ROBOT_TINYML`) para recibir rutas desde el teléfono e inferencia TinyML INT8 (`20 Hz`) sobre lecturas ToF. |

---

## 1. Requisitos previos en Arduino IDE (una sola vez)

1. **Soporte ESP32:** en `Archivo -> Preferencias` (URLs adicionales de tarjetas), agregar:
   `https://espressif.github.io/arduino-esp32/package_esp32_index.json`
   Luego ir al **Gestor de Tarjetas** (`Herramientas -> Placa -> Gestor de tarjetas`) e instalar **`esp32` by Espressif Systems**.
2. **Librería para `U1`:** en el **Gestor de Bibliotecas** (`Herramientas -> Administrar Bibliotecas`), buscar **`Adafruit_VL53L0X`** e instalarla (aceptar instalar sus dependencias como `Adafruit BusIO` si Arduino IDE lo pide).
   - No necesitás instalar librerías de pantalla OLED para la baquelita.
   - Para el **ESP32-S3 (`U_S3`)** no hace falta ninguna librería externa (`WiFi` y `WebServer` ya vienen con el paquete `esp32`).

---

## 2. Paso a paso para subir el firmware en Arduino IDE

> [!IMPORTANT]
> **Seguridad eléctrica antes de conectar USB:**
> - Poné el interruptor de batería **`SW1` en OFF** en la baquelita.
> - Para flashear el **ESP32-S3 (`U_S3`)**, **desconectá al menos el cable `+5V` de `J_BUS` Pin 2** (o desconectá los 4 cables de `J_BUS`) para que el USB de la PC no alimente hacia atrás el riel `VIN` de la placa base.

### A. Subir firmware a `U1` (DOIT ESP32 DevKit v1)

1. En Arduino IDE: `Archivo -> Abrir...` y seleccioná `software/firmware/u1_baquelita/u1_baquelita.ino`.
2. En `Herramientas -> Placa` elegí **`DOIT ESP32 DEVKIT V1`** (no hace falta configurar pines ni flags manuales; el sketch detecta esta placa automáticamente).
3. En `Herramientas -> Puerto` elegí el puerto serie donde apareció el ESP32 (`COMx` en Windows o `/dev/ttyUSB0` en Linux).
4. Hacé clic en **Subir** (`Ctrl+U`). Si queda esperando en `Connecting...`, mantené presionado el botón **`BOOT`** del ESP32 hasta que empiece a escribir.

### B. Subir firmware a `U_S3` (ESP32-S3-DevKitC-1)

1. Con el `+5V` de `J_BUS` desconectado, conectá el cable USB al ESP32-S3 (preferentemente al puerto etiquetado **`USB`**; si usás el puerto **`UART`**, fijate en el paso 3).
2. En Arduino IDE: `Archivo -> Abrir...` y seleccioná `software/firmware/u_s3_tinyml/u_s3_tinyml.ino`.
3. Configurá en `Herramientas`:
   - **Placa:** **`ESP32S3 Dev Module`**
   - **USB CDC On Boot:** **`Enabled`** si conectaste al puerto **`USB`** (o `Disabled` si conectaste al puerto **`UART`**)
   - **Upload Speed:** `921600` (o `460800` si tu cable USB es largo)
4. En `Herramientas -> Puerto` elegí el puerto del ESP32-S3 (`COMx` o `/dev/ttyACM0` / `/dev/ttyUSB0`).
5. Hacé clic en **Subir** (`Ctrl+U`).

---

## 3. Puente `J_BUS` y Uso desde el Teléfono

Reconectá los 4 cables entre `J_BUS` (baquelita) y `U_S3` antes de encender `SW1`:

| `J_BUS` | Señal | `U1` (DOIT ESP32) | `U_S3` (ESP32-S3-DevKitC-1) |
|---|---|---|---|
| `Pin 2` | `+5V` | Riel `VIN` | Pin `21` (`5V`) |
| `Pin 6` | `DGND` | `GND` común | Pin `22` (`GND`) |
| `Pin 8` | `U_S3 -> U1` | `GPIO16` (`RX2` vía `R8 330R`) | Pin `10` (`GPIO17`) |
| `Pin 10` | `U1 -> U_S3` | `GPIO17` (`TX2` vía `R9 330R`) | Pin `11` (`GPIO18`) |

1. Encendé `SW1`.
2. Conectá el teléfono al Wi-Fi **`AJV_ROBOT_TINYML`** (contraseña: `ajv12345`).
3. Abrí el navegador en **`http://192.168.4.1/`** para enviar waypoints (`rumbo:duracion_ms:velocidad`), monitorear ToF/batería en tiempo real o frenar de emergencia.
