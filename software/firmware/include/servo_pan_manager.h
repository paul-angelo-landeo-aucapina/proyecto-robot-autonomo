#pragma once

#include <Arduino.h>
#include "robot_config.h"

/**
 * @class ServoPanManager
 * @brief Jitter-free 50 Hz hardware LEDC controller for the SG90 camera pan turret.
 *        Includes angular clamping (-85..+85 deg) and slew-rate limiting to damp current spikes.
 */
class ServoPanManager {
public:
    static constexpr float MIN_ANGLE_DEG = -85.0f;
    static constexpr float MAX_ANGLE_DEG =  85.0f;
    static constexpr float MAX_SLEW_DPS  = 180.0f; // Max pan speed (deg/s) to reduce SG90 inrush

    ServoPanManager();

    bool begin();
    void setTargetAngle(float angleDeg);
    void update(float dtSec);

    float getCurrentAngle() const { return _currentAngleDeg; }
    float getTargetAngle() const { return _targetAngleDeg; }
    bool isEnabled() const { return _enabled; }

private:
    bool _enabled;
    float _currentAngleDeg;
    float _targetAngleDeg;

    void writePulseUs(uint16_t pulseUs);
};
