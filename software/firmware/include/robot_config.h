#pragma once

#include <Arduino.h>

/**
 * @file robot_config.h
 * @brief Canonical ESP32-S3-DevKitC-1 pinout, kinematics, and thresholds for the
 *        2WD MDF Robot (14.9 x 10/15 cm) with AJV 9x15 cm modular carrier PCB.
 */

namespace Config {

// --- Physical & Kinematic Parameters (MDF 14.9 x 10.0 / 15.0 cm) ---
constexpr float WHEEL_RADIUS   = 0.0330f; // Meters (66 mm diameter / 2)
constexpr float TRACK_WIDTH    = 0.1300f; // Meters (130 mm effective track width)
constexpr float WHEELBASE_SPAN = 0.0680f; // Meters (68 mm axle-to-front-caster)
constexpr float MAX_LINEAR_VEL = 0.35f;   // Max speed approx 0.35 m/s at 6.5V TT motor

// --- Motor Driver Pins (TB6612FNG on AJV Carrier) ---
constexpr int PIN_STBY = 47; // Standby pin (HIGH = Active)

// Left Motor (Motor A)
constexpr int PIN_PWMA = 16; // PWM speed control (LEDC)
constexpr int PIN_AIN1 = 17; // Direction logic 1
constexpr int PIN_AIN2 = 18; // Direction logic 2

// Right Motor (Motor B)
constexpr int PIN_PWMB = 42; // PWM speed control (LEDC)
constexpr int PIN_BIN1 = 41; // Direction logic 1
constexpr int PIN_BIN2 = 40; // Direction logic 2

// PWM Configuration (LEDC Timer)
constexpr int PWM_FREQ       = 20000; // 20 kHz (inaudible frequency, no motor hum)
constexpr int PWM_RESOLUTION = 8;     // 8-bit resolution (0 - 255)
constexpr int PWM_CH_A       = 0;     // LEDC Channel for Left Motor
constexpr int PWM_CH_B       = 1;     // LEDC Channel for Right Motor

// --- Primary I2C0 Bus (Critical Control Sensors: MPU6050 + 2x VL53L0X) ---
constexpr int PIN_I2C0_SDA   = 8;
constexpr int PIN_I2C0_SCL   = 9;
constexpr uint32_t I2C_FREQ  = 400000; // 400 kHz Fast-Mode I2C

// --- Secondary I2C1 Bus (Dual SSD1306 OLED Displays, isolated from ToF/IMU) ---
constexpr int PIN_I2C1_SDA   = 12;
constexpr int PIN_I2C1_SCL   = 13;

// --- I2C Device Addresses ---
constexpr uint8_t ADDR_MPU6050   = 0x68; // GY-521 AD0 tied to GND
constexpr uint8_t ADDR_TOF_LEFT  = 0x30; // Reassigned dynamically via XSHUT
constexpr uint8_t ADDR_TOF_RIGHT = 0x29; // Kept at default VL53L0X address
constexpr uint8_t ADDR_OLED_1    = 0x3C; // Primary SSD1306 on I2C1
constexpr uint8_t ADDR_OLED_2    = 0x3D; // Secondary SSD1306 on I2C1 (or 0x3C if JP1/JP2 on I2C0)
constexpr bool OLED_2_ON_I2C0    = false; // Set true if JP1/JP2 jumpers select I2C0 (both 0x3C)

// --- ToF XSHUT & IMU Interrupt Pins ---
constexpr int PIN_XSHUT_LEFT  = 10; // Active high enable for Left ToF
constexpr int PIN_XSHUT_RIGHT = 11; // Active high enable for Right ToF
constexpr int PIN_IMU_INT     = 14; // Optional MPU6050 INT pin

// --- INMP441 I2S Digital MEMS Microphone ---
constexpr int PIN_I2S_WS  = 4; // LRCLK / Word Select
constexpr int PIN_I2S_SCK = 5; // BCLK / Bit Clock
constexpr int PIN_I2S_SD  = 6; // DOUT / Serial Data

// --- Battery Voltage Sense (2S 18650 via 100k / 47k divider) ---
constexpr int PIN_VBAT_ADC         = 1;     // ADC1_CH0 (Wi-Fi safe)
constexpr float VBAT_DIVIDER_RATIO = 3.128f;// (100k + 47k) / 47k
constexpr float VBAT_EMPTY_V       = 6.40f; // 3.2V/cell cutoff
constexpr float VBAT_FULL_V        = 8.40f; // 4.2V/cell full

// --- Gyro Orientation Polarity (+1.0f = Z-up CCW positive, -1.0f if inverted) ---
constexpr float GYRO_Z_SIGN = 1.0f;

// --- Navigation & Control Thresholds ---
constexpr uint16_t TOF_OBSTACLE_DIST_MM = 180; // Trigger obstacle pivot at 180 mm
constexpr uint16_t TOF_CRITICAL_DIST_MM = 80;  // Emergency reverse trigger at 80 mm
constexpr float HEADING_KP              = 2.852f; // Tuned Heading Hold Kp
constexpr float HEADING_KI              = 0.384f; // Tuned Heading Hold Ki
constexpr float ROTATION_SPEED_PWM      = 150.0f; // PWM speed for 90-degree pivot turns

// --- Timing Loops ---
constexpr uint32_t CONTROL_LOOP_MS  = 20;  // 50 Hz deterministic control loop
constexpr uint32_t DISPLAY_LOOP_MS  = 125; // 8 Hz non-blocking OLED refresh
constexpr uint32_t TELEMETRY_MS     = 250; // 4 Hz Serial telemetry

} // namespace Config
