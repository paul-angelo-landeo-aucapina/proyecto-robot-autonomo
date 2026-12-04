#pragma once

#include <Arduino.h>

/**
 * @file robot_config.h
 * @brief Canonical pinout, kinematics, and thresholds for the Baquelita U1 controller
 *        (DOIT ESP32 DevKit v1 soldered on kicad_esp32_pizero_baquelita + off-board ESP32-S3 via J_BUS).
 */

namespace Config {

// --- Physical & Kinematic Parameters (MDF 14.9 x 10.0 / 15.0 cm) ---
constexpr float WHEEL_RADIUS   = 0.0330f; // Meters (66 mm diameter / 2)
constexpr float TRACK_WIDTH    = 0.1300f; // Meters (130 mm effective track width)
constexpr float WHEELBASE_SPAN = 0.0680f; // Meters (68 mm axle-to-front-caster)
constexpr float MAX_LINEAR_VEL = 0.35f;   // Max speed approx 0.35 m/s at 6.5V TT motor

// --- PWM Configuration (LEDC Timer @ 20 kHz) ---
constexpr int PWM_FREQ         = 20000;   // 20 kHz (inaudible frequency, no motor hum)
constexpr int PWM_RESOLUTION   = 8;       // 8-bit resolution (0 - 255)
constexpr int PWM_CH_A         = 0;       // LEDC Channel for Left Motor
constexpr int PWM_CH_B         = 1;       // LEDC Channel for Right Motor

// --- U1 (DOIT ESP32 DevKit v1) Motor Driver (U2 TB6612FNG) ---
constexpr int PIN_STBY         = 25;
constexpr int PIN_PWMA         = 18;
constexpr int PIN_AIN1         = 19;
constexpr int PIN_AIN2         = 23;
constexpr int PIN_PWMB         = 5;
constexpr int PIN_BIN1         = 26;
constexpr int PIN_BIN2         = 27;

// --- Primary I2C0 Bus (U4 MPU6050 + J5 Front VL53L0X + J6 Rear VL53L0X) ---
constexpr int PIN_I2C0_SDA     = 21;
constexpr int PIN_I2C0_SCL     = 22;
constexpr uint32_t I2C_FREQ    = 400000;

// --- ToF XSHUT Pins (Front = J5 / GPIO32 -> 0x30, Rear = J6 / GPIO33 -> 0x29) ---
constexpr int PIN_XSHUT_LEFT   = 32;
constexpr int PIN_XSHUT_RIGHT  = 33;
constexpr bool TOF_FRONT_REAR_LAYOUT = true;

// --- Battery Voltage Sense (2S 18650 via 100k / 47k divider on input-only GPIO34) ---
constexpr int PIN_VBAT_ADC     = 34;

// --- Off-board ESP32-S3 Coprocessor UART2 Bridge (J_BUS Pins 8 & 10 via R8/R9 330R) ---
constexpr int PIN_S3_RX        = 16;      // U1 GPIO16 (RX2) <- R8 (330R) <- J_BUS:8 <- U_S3 GPIO17 (TX1)
constexpr int PIN_S3_TX        = 17;      // U1 GPIO17 (TX2) -> R9 (330R) -> J_BUS:10 -> U_S3 GPIO18 (RX1)
constexpr uint32_t S3_UART_BAUD   = 115200;
constexpr uint32_t S3_WATCHDOG_MS = 800;

// --- I2C Device Addresses ---
constexpr uint8_t ADDR_MPU6050   = 0x68; // GY-521 AD0 tied to GND
constexpr uint8_t ADDR_TOF_LEFT  = 0x30; // J5 Front ToF (reassigned dynamically via XSHUT GPIO32)
constexpr uint8_t ADDR_TOF_RIGHT = 0x29; // J6 Rear ToF (default VL53L0X address)

// --- Battery Divider Scaling ---
constexpr float VBAT_DIVIDER_RATIO = 3.128f; // (100k + 47k) / 47k
constexpr float VBAT_EMPTY_V       = 6.40f;  // 3.2V/cell cutoff
constexpr float VBAT_FULL_V        = 8.40f;  // 4.2V/cell full

// --- Gyro Orientation Polarity (+1.0f = Z-up CCW positive, -1.0f if inverted) ---
constexpr float GYRO_Z_SIGN = 1.0f;

// --- Navigation & Control Thresholds ---
constexpr uint16_t TOF_OBSTACLE_DIST_MM = 180;   // Trigger obstacle pivot at 180 mm
constexpr uint16_t TOF_CRITICAL_DIST_MM = 80;    // Emergency reverse trigger at 80 mm
constexpr uint16_t TOF_CRITICAL_REAR_MM = 90;    // Stop reverse immediately if rear ToF < 90 mm
constexpr uint16_t TOF_SAFE_REVERSE_MM  = 140;   // Minimum rear clearance required before backing up
constexpr uint16_t TOF_MAX_VALID_MM     = 2200;  // Upper bound for valid VL53L0X range readings
constexpr uint16_t TOF_CLEAR_DEFAULT_MM = 2000;  // Fallback clear reading when out-of-range
constexpr float HEADING_KP              = 2.852f;// Tuned Heading Hold Kp
constexpr float HEADING_KI              = 0.384f;// Tuned Heading Hold Ki
constexpr float ROTATION_SPEED_PWM      = 150.0f;// PWM speed for 90-degree pivot turns

// --- Timing Loops ---
constexpr uint32_t CONTROL_LOOP_MS = 20;  // 50 Hz deterministic control loop
constexpr uint32_t S3_TELEMETRY_MS = 50;  // 20 Hz UART2 telemetry to ESP32-S3 TinyML node
constexpr uint32_t TELEMETRY_MS    = 250; // 4 Hz USB Serial debug telemetry

} // namespace Config
