# Robot Firmware (Dual-MCU Architecture)

The robot splits responsibilities across two microcontrollers connected through the 4-wire `J_BUS` UART bridge on `hardware/electronics/kicad_esp32_pizero_baquelita/`:

| Target | MCU / Location | PlatformIO Env | Arduino Sketch / Entry | Role |
|---|---|---|---|---|
| **`U1`** | **DOIT ESP32 DevKit v1** (soldered on baquelita PCB) | `esp32doit-devkit-v1` | `src/` + `include/` (`-DTARGET_ESP32_DOIT_PIZERO=1`) | `50 Hz` motor PWM (`TB6612FNG`), `I2C0` sensors (`MPU6050` + Front/Rear `VL53L0X`), `VBAT` ADC, local collision fail-safe, `UART2` bridge (`RX2=16`, `TX2=17`). |
| **`U_S3`** | **ESP32-S3-DevKitC-1** (off-board on `J_BUS` Dupont wires) | `esp32-s3-tinyml-node` | `src_s3/main_s3.cpp` & `../ai_training/tinyml_esp32s3/esp32s3_runtime/tinyml_route_node.ino` | Wi-Fi SoftAP phone route server (`AJV_ROBOT_TINYML`), `20 Hz` INT8 TinyML obstacle inference (`tof_tinyml_inference.h`), `UART1` bridge (`TX1=17`, `RX1=18`). |

## Hardware Bridge (`J_BUS` <-> `ESP32-S3-DevKitC-1`)

| `J_BUS` Pin | Signal | `U1` (DOIT ESP32) | `U_S3` (ESP32-S3-DevKitC-1) |
|---|---|---|---|
| `Pin 2` | `+5V` | Board `VIN` rail | Pin `21` (`5V`) |
| `Pin 6` | `DGND` | Common `GND` | Pin `22` (`GND`) |
| `Pin 8` | `U_S3 -> U1` | `GPIO16` (`RX2` via `R8 330R`) | Pin `10` (`GPIO17`, `UART1_TX`) |
| `Pin 10` | `U1 -> U_S3` | `GPIO17` (`TX2` via `R9 330R`) | Pin `11` (`GPIO18`, `UART1_RX`) |

On `U1`, `ENABLE_DISPLAY`, `ENABLE_MIC_AUDIO`, and `ENABLE_SERVO_PAN` are `false` because those peripherals were removed on the physical baquelita board.

## Unified UART Protocol (`115200 baud`)

- **`U1 -> U_S3` (`20 Hz`, every `50 ms`):**
  - `TEL:<front_mm>,<rear_mm>,<hdg_deg>,<vbat_v>,<u1_state>\n`
- **`U_S3 -> U1`:**
  - `CMD:RESET_HDG\n`, `CMD:START\n`, `CMD:STOP\n`, `CMD:ESTOP\n`
  - `$TINYML,<lin_pwm>,<steer_pwm>,<act>\n` (actions: `0=FOLLOW_ROUTE`, `1=CAUTION_SLOW`, `2=AVOID_TURN`, `3=EMERGENCY_STOP`)
  - Local `U1` hardware safety thresholds (`front < 180 mm` critical `< 80 mm`, `rear < 90 mm`, `PI_WATCHDOG_MS = 800 ms`) always override high-level velocity commands.

## Phone Route Interface (`U_S3`)

1. Connect phone to Wi-Fi SoftAP **`AJV_ROBOT_TINYML`** (password: `ajv12345`).
2. Open `http://192.168.4.1/` in the browser, or call HTTP endpoints:
   - `POST /route?waypoints=0:3000:0.65;90:2500:0.60` (or `heading_deg`, `duration_ms`, `speed`)
   - `POST /stop`
   - `GET /status`

## Build Commands

Using PlatformIO:

```bash
cd software/firmware
pio run -e esp32doit-devkit-v1
pio run -e esp32-s3-tinyml-node
```

Using `arduino-cli` (`esp32:esp32` core):

```bash
# U_S3 sketch folder must match tinyml_route_node.ino when built standalone, or build from esp32s3_runtime via staging/symlink
# U1 is built with -DTARGET_ESP32_DOIT_PIZERO=1 against esp32:esp32:esp32doit-devkit-v1
```
