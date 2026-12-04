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
    uint16_t distLeftMm;   // Left ToF (dual_frontal) or Front ToF (front_rear), 0x30
    uint16_t distRightMm;  // Right ToF (dual_frontal) or Rear ToF (front_rear), 0x29
    float yawRateDps;      // Angular velocity around Z axis (degrees/sec, +CCW)
    float headingDeg;      // Integrated heading angle (degrees, +CCW / Left)
    float vbatVolts;       // 2S Li-Ion pack voltage (V)
    uint8_t vbatPercent;   // Estimated battery percentage (0 - 100%)
    bool leftValid;        // True if 0x30 reading is valid
    bool rightValid;       // True if 0x29 reading is valid

    uint16_t distFrontMm() const { return distLeftMm; }
    uint16_t distRearMm() const { return distRightMm; }
    bool frontValid() const { return leftValid; }
    bool rearValid() const { return rightValid; }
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
    bool _mpuReady;
    bool _tofFrontReady;
    bool _tofRearReady;

    bool initMPU6050();
    float readRawGyroZ();
    void updateBatteryVoltage();
    void scanI2C0Bus();
    static void readToFDistance(Adafruit_VL53L0X& tof, bool ready, uint16_t& outMm, bool& outValid);
};
