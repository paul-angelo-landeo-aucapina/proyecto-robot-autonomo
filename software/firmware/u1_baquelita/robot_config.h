#pragma once

#include <Arduino.h>

// Auto-select Baquelita U1 target when building for classic ESP32 (Arduino IDE: DOIT ESP32 DEVKIT V1)
#if !defined(TARGET_ESP32_DOIT_PIZERO) && defined(ESP32) && !defined(CONFIG_IDF_TARGET_ESP32S3)
#define TARGET_ESP32_DOIT_PIZERO 1
#endif

/**
 * @file robot_config.h
 * @brief Canonical pinout, kinematics, and thresholds for the 2WD MDF Robot (14.9 x 10/15 cm):
 *        - TARGET_ESP32_DOIT_PIZERO: DOIT ESP32 DevKit v1 (U1 on baquelita PCB) + ESP32-S3-DevKitC-1 (U_S3 via J_BUS)
 *        - Default: ESP32-S3-DevKitC-1 (44-pin) standalone on AJV v2.0 9x15 cm PCB (Dual OLED)
 */

namespace Config {

// --- Physical & Kinematic Parameters (MDF 14.9 x 10.0 / 15.0 cm) ---
constexpr float WHEEL_RADIUS   = 0.0330f; // Meters (66 mm diameter / 2)
constexpr float TRACK_WIDTH    = 0.1300f; // Meters (130 mm effective track width)
constexpr float WHEELBASE_SPAN = 0.0680f; // Meters (68 mm axle-to-front-caster)
constexpr float MAX_LINEAR_VEL = 0.35f;   // Max speed approx 0.35 m/s at 6.5V TT motor

// PWM Configuration (LEDC Timer)
constexpr int PWM_FREQ         = 20000;   // 20 kHz (inaudible frequency, no motor hum)
constexpr int PWM_RESOLUTION   = 8;       // 8-bit resolution (0 - 255)
constexpr int PWM_CH_A         = 0;       // LEDC Channel for Left Motor
constexpr int PWM_CH_B         = 1;       // LEDC Channel for Right Motor
constexpr int PWM_CH_SERVO     = 2;       // LEDC Channel for SG90 50 Hz Pan Servo
constexpr int SERVO_PWM_FREQ   = 50;      // 50 Hz standard hobby servo frame rate
constexpr int SERVO_PWM_RES    = 14;      // 14-bit resolution (16384 ticks per 20 ms)

#if defined(TARGET_ESP32_DOIT_PIZERO)

// ============================================================================
// VARIANT B: Baquelita U1 (DOIT ESP32 DevKit v1) + Off-board ESP32-S3 Coprocessor (J_BUS)
// ============================================================================
constexpr int PIN_STBY         = 25;
constexpr int PIN_PWMA         = 18;
constexpr int PIN_AIN1         = 19;
constexpr int PIN_AIN2         = 23;
constexpr int PIN_PWMB         = 5;
constexpr int PIN_BIN1         = 26;
constexpr int PIN_BIN2         = 27;

// Primary I2C0 Bus (MPU6050 + 2x VL53L0X)
constexpr int PIN_I2C0_SDA     = 21;
constexpr int PIN_I2C0_SCL     = 22;
constexpr uint32_t I2C_FREQ    = 400000;

// Secondary I2C1 Bus (SSD1306 OLED removed on physical baquelita board)
constexpr int PIN_I2C1_SDA     = 4;
constexpr int PIN_I2C1_SCL     = 14;
constexpr bool ENABLE_DISPLAY   = false;
constexpr bool ENABLE_DUAL_OLED = false;
constexpr bool OLED_2_ON_I2C0   = false;

// ToF XSHUT & IMU Interrupt Pins (MPU6050 polled via I2C0; INT pin not wired)
constexpr int PIN_XSHUT_LEFT   = 32;
constexpr int PIN_XSHUT_RIGHT  = 33;
constexpr int PIN_IMU_INT      = -1;

// INMP441 I2S Digital MEMS Microphone (removed on baquelita)
constexpr bool ENABLE_MIC_AUDIO = false;
constexpr int PIN_I2S_WS       = 2;
constexpr int PIN_I2S_SCK      = 15;
constexpr int PIN_I2S_SD       = 39;

// Battery Voltage Sense (2S 18650 2000mAh via 100k / 47k divider on input-only GPIO34)
constexpr int PIN_VBAT_ADC     = 34;

// ToF Topology: false = 2x Front (±20° L/R), true = Front (0°, 0x30) + Rear (180°, 0x29)
constexpr bool TOF_FRONT_REAR_LAYOUT = true;

// Off-board Coprocessor UART2 Bridge via J_BUS (ESP32-S3 TinyML + Wi-Fi route node)
constexpr bool ENABLE_SERVO_PAN        = false;
constexpr bool ENABLE_PI_VISION_BRIDGE = true;
constexpr int PIN_SERVO_PAN    = -1;
constexpr int PIN_PI_RX        = 16;      // U1 RX2 <- R8 (330R) <- J_BUS:8 <- ESP32-S3 GPIO17 (TX1)
constexpr int PIN_PI_TX        = 17;      // U1 TX2 -> R9 (330R) -> J_BUS:10 -> ESP32-S3 GPIO18 (RX1)
constexpr uint32_t PI_UART_BAUD = 115200;
constexpr uint32_t PI_WATCHDOG_MS = 800;

#else

// ============================================================================
// VARIANT A: AJV v2.0 (ESP32-S3-DevKitC-1 44-pin Standalone + Dual OLED)
// ============================================================================
constexpr int PIN_STBY         = 47;
constexpr int PIN_PWMA         = 16;
constexpr int PIN_AIN1         = 17;
constexpr int PIN_AIN2         = 18;
constexpr int PIN_PWMB         = 42;
constexpr int PIN_BIN1         = 41;
constexpr int PIN_BIN2         = 40;

// Primary I2C0 Bus (MPU6050 + 2x VL53L0X)
constexpr int PIN_I2C0_SDA     = 8;
constexpr int PIN_I2C0_SCL     = 9;
constexpr uint32_t I2C_FREQ    = 400000;

// Secondary I2C1 Bus (Dual SSD1306 OLED Displays)
constexpr int PIN_I2C1_SDA     = 12;
constexpr int PIN_I2C1_SCL     = 13;
constexpr bool ENABLE_DISPLAY   = true;
constexpr bool ENABLE_DUAL_OLED = true;
constexpr bool OLED_2_ON_I2C0   = false; // Set true if JP1/JP2 jumpers select I2C0 (both 0x3C)

// ToF XSHUT & IMU Interrupt Pins
constexpr int PIN_XSHUT_LEFT   = 10;
constexpr int PIN_XSHUT_RIGHT  = 11;
constexpr int PIN_IMU_INT      = 14;

// INMP441 I2S Digital MEMS Microphone
constexpr bool ENABLE_MIC_AUDIO = true;
constexpr int PIN_I2S_WS       = 4;
constexpr int PIN_I2S_SCK      = 5;
constexpr int PIN_I2S_SD       = 6;

// Battery Voltage Sense (2S 18650 via 100k / 47k divider)
constexpr int PIN_VBAT_ADC     = 1;      // ADC1_CH0

// ToF Topology: false = 2x Front (±20° L/R)
constexpr bool TOF_FRONT_REAR_LAYOUT = false;

// Optional Servo / Vision Bridge (disabled on standalone v2.0)
constexpr bool ENABLE_SERVO_PAN        = false;
constexpr bool ENABLE_PI_VISION_BRIDGE = false;
constexpr int PIN_SERVO_PAN    = -1;
constexpr int PIN_PI_RX        = -1;
constexpr int PIN_PI_TX        = -1;
constexpr uint32_t PI_UART_BAUD = 115200;
constexpr uint32_t PI_WATCHDOG_MS = 800;

#endif

// --- I2C Device Addresses ---
constexpr uint8_t ADDR_MPU6050   = 0x68; // GY-521 AD0 tied to GND
constexpr uint8_t ADDR_TOF_LEFT  = 0x30; // Reassigned dynamically via XSHUT (Front ToF in Front/Rear layout)
constexpr uint8_t ADDR_TOF_RIGHT = 0x29; // Kept at default VL53L0X address (Rear ToF in Front/Rear layout)
constexpr uint8_t ADDR_OLED_1    = 0x3C; // Primary SSD1306 on I2C1
constexpr uint8_t ADDR_OLED_2    = 0x3D; // Secondary SSD1306 on I2C1 (or 0x3C if JP1/JP2 on I2C0)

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
constexpr float HEADING_KP              = 2.852f;// Tuned Heading Hold Kp
constexpr float HEADING_KI              = 0.384f;// Tuned Heading Hold Ki
constexpr float ROTATION_SPEED_PWM      = 150.0f;// PWM speed for 90-degree pivot turns

// --- Timing Loops ---
constexpr uint32_t CONTROL_LOOP_MS     = 20;  // 50 Hz deterministic control loop
constexpr uint32_t BRIDGE_TELEMETRY_MS = 50;  // 20 Hz UART2 telemetry to ESP32-S3 TinyML node
constexpr uint32_t DISPLAY_LOOP_MS     = 125; // 8 Hz non-blocking OLED refresh
constexpr uint32_t TELEMETRY_MS        = 250; // 4 Hz USB Serial debug telemetry

} // namespace Config
