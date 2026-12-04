#include "servo_pan_manager.h"

ServoPanManager::ServoPanManager()
    : _enabled(false), _currentAngleDeg(0.0f), _targetAngleDeg(0.0f) {}

bool ServoPanManager::begin() {
    if (Config::PIN_SERVO_PAN < 0) {
        _enabled = false;
        return false;
    }

#if defined(ESP_ARDUINO_VERSION_MAJOR) && (ESP_ARDUINO_VERSION_MAJOR >= 3)
    ledcAttach(Config::PIN_SERVO_PAN, Config::SERVO_PWM_FREQ, Config::SERVO_PWM_RES);
#else
    ledcSetup(Config::PWM_CH_SERVO, Config::SERVO_PWM_FREQ, Config::SERVO_PWM_RES);
    ledcAttachPin(Config::PIN_SERVO_PAN, Config::PWM_CH_SERVO);
#endif

    _enabled = true;
    _currentAngleDeg = 0.0f;
    _targetAngleDeg = 0.0f;
    writePulseUs(1500);
    Serial.printf("[OK] SG90 Camera Pan Servo initialized on GPIO %d (50 Hz LEDC)\n", Config::PIN_SERVO_PAN);
    return true;
}

void ServoPanManager::setTargetAngle(float angleDeg) {
    _targetAngleDeg = constrain(angleDeg, MIN_ANGLE_DEG, MAX_ANGLE_DEG);
}

void ServoPanManager::update(float dtSec) {
    if (!_enabled) {
        return;
    }

    float maxStep = MAX_SLEW_DPS * dtSec;
    float err = _targetAngleDeg - _currentAngleDeg;
    if (fabsf(err) <= maxStep) {
        _currentAngleDeg = _targetAngleDeg;
    } else if (err > 0.0f) {
        _currentAngleDeg += maxStep;
    } else {
        _currentAngleDeg -= maxStep;
    }

    // Map [-90..+90 deg] -> [550..2450 us]
    float norm = (_currentAngleDeg + 90.0f) / 180.0f;
    uint16_t pulseUs = (uint16_t)constrain(550.0f + norm * 1900.0f, 550.0f, 2450.0f);
    writePulseUs(pulseUs);
}

void ServoPanManager::writePulseUs(uint16_t pulseUs) {
    // 50 Hz period = 20000 us; 14-bit resolution = 16384 ticks
    uint32_t duty = ((uint32_t)pulseUs * ((1UL << Config::SERVO_PWM_RES) - 1UL)) / 20000UL;
#if defined(ESP_ARDUINO_VERSION_MAJOR) && (ESP_ARDUINO_VERSION_MAJOR >= 3)
    ledcWrite(Config::PIN_SERVO_PAN, duty);
#else
    ledcWrite(Config::PWM_CH_SERVO, duty);
#endif
}
