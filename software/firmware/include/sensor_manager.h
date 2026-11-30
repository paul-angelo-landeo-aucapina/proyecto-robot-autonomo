#pragma once

#include <Arduino.h>
#include <Wire.h>
#include <Adafruit_VL53L0X.h>
#include "robot_config.h"

/**
 * @struct SensorReadings
 * @brief Aggregated readings from ToF perception, inertial yaw, and battery monitor.
 */
struct SensorReadings {
    uint16_t distLeftMm;   // Distance measured by Left ToF (0 - 2000 mm)
    uint16_t distRightMm;  // Distance measured by Right ToF (0 - 2000 mm)
    float yawRateDps;      // Angular velocity around Z axis (degrees/sec, +CCW)
    float headingDeg;      // Integrated heading angle (degrees, +CCW / Left)
    float vbatVolts;       // 2S Li-Ion pack voltage (V)
    uint8_t vbatPercent;   // Estimated battery percentage (0 - 100%)
    bool leftValid;        // True if left reading is valid
    bool rightValid;       // True if right reading is valid
};

/**
 * @class SensorManager
 * @brief Orchestrates I2C0 initialization, sequential ToF XSHUT address assignment,
 *        MPU6050 gyro drift calibration, and battery ADC sampling.
 */
class SensorManager {
public:
    SensorManager();

    /**
     * @brief Initialize I2C0 bus, boot ToF sensors sequentially, wake MPU6050, and configure VBAT ADC.
     * @return true if all I2C sensors initialized successfully.
     */
    bool begin();

    /**
     * @brief Calibrate gyro bias while robot is stationary (runs in setup).
     * @param samples Number of samples to average (default: 200).
     */
    void calibrateGyro(uint16_t samples = 200);

    /**
     * @brief Update sensor readings, battery telemetry, and integrate heading at 50 Hz.
     * @param dtSec Time delta since last update in seconds.
     */
    void update(float dtSec);

    /**
     * @brief Reset integrated heading angle to zero.
     */
    void resetHeading();

    const SensorReadings& getReadings() const { return _readings; }

private:
    Adafruit_VL53L0X _tofLeft;
    Adafruit_VL53L0X _tofRight;
    SensorReadings _readings;

    float _gyroZOffset;
    float _currentHeading;

    bool initMPU6050();
    float readRawGyroZ();
    void updateBatteryVoltage();
};
