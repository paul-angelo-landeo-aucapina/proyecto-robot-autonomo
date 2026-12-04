#include "navigation_controller.h"

NavigationController::NavigationController(SensorManager& sensors, TB6612Driver& motors)
    : _sensors(sensors), _motors(motors), _state(NAV_STOP),
      _targetHeading(0.0f), _headingIntegral(0.0f), _stateTimer(0) {}

void NavigationController::begin() {
    _state = NAV_STOP;
    _targetHeading = 0.0f;
    _headingIntegral = 0.0f;
    _motors.stop();
}

void NavigationController::start() {
    _targetHeading = _sensors.getReadings().headingDeg;
    _headingIntegral = 0.0f;
    _state = NAV_FORWARD;
    _motors.enable();
    Serial.println("[NAV] Autonomous Navigation Started - Moving FORWARD");
}

void NavigationController::stop() {
    _state = NAV_STOP;
    _motors.stop();
    Serial.println("[NAV] Autonomous Navigation Stopped");
}

void NavigationController::update(float dtSec) {
    const SensorReadings& readings = _sensors.getReadings();

    switch (_state) {
        case NAV_STOP:
            _motors.stop();
            break;

        case NAV_FORWARD:
            handleForward(readings, dtSec);
            break;

        case NAV_BACKUP:
            handleBackup();
            break;

        case NAV_PIVOT_TURN:
            handlePivotTurn(readings);
            break;

        case NAV_EMERGENCY:
            _motors.brake();
            break;
    }
}

void NavigationController::handleForward(const SensorReadings& readings, float dtSec) {
    if (Config::TOF_FRONT_REAR_LAYOUT) {
        // Front/Rear ToF topology: protect forward travel with Front ToF (0x30) only
        if (readings.distFrontMm() < Config::TOF_CRITICAL_DIST_MM) {
            _motors.brake();
            if (readings.distRearMm() > Config::TOF_SAFE_REVERSE_MM) {
                Serial.printf("[NAV] Front critical (%d mm, Rear %d mm) -> BACKUP\n",
                              readings.distFrontMm(), readings.distRearMm());
                _state = NAV_BACKUP;
            } else {
                _pivotSign = -_pivotSign;
                _targetHeading = readings.headingDeg + (_pivotSign * 90.0f);
                Serial.printf("[NAV] Front & Rear blocked (%d/%d mm) -> PIVOT %.1f deg\n",
                              readings.distFrontMm(), readings.distRearMm(), _targetHeading);
                _state = NAV_PIVOT_TURN;
            }
            _stateTimer = millis();
            return;
        }

        if (readings.distFrontMm() < Config::TOF_OBSTACLE_DIST_MM) {
            _motors.brake();
            _state = NAV_PIVOT_TURN;
            _pivotSign = -_pivotSign;
            _targetHeading = readings.headingDeg + (_pivotSign * 90.0f);
            Serial.printf("[NAV] Front obstacle (%d mm). Pivoting to %.1f deg\n",
                          readings.distFrontMm(), _targetHeading);
            _stateTimer = millis();
            return;
        }
    } else {
        // Dual-Front (±20° L/R) ToF topology
        if (readings.distLeftMm < Config::TOF_CRITICAL_DIST_MM ||
            readings.distRightMm < Config::TOF_CRITICAL_DIST_MM) {
            Serial.printf("[NAV] Critical distance detected (L:%d, R:%d mm) -> BACKUP\n",
                          readings.distLeftMm, readings.distRightMm);
            _motors.brake();
            _state = NAV_BACKUP;
            _stateTimer = millis();
            return;
        }

        if (readings.distLeftMm < Config::TOF_OBSTACLE_DIST_MM ||
            readings.distRightMm < Config::TOF_OBSTACLE_DIST_MM) {
            _motors.brake();
            _state = NAV_PIVOT_TURN;

            if (readings.distLeftMm < readings.distRightMm) {
                // Left is blocked -> Turn Right (CW = -90 degrees)
                _targetHeading = readings.headingDeg - 90.0f;
                Serial.printf("[NAV] Obstacle on Left (%d mm). Turning RIGHT to target %.1f deg\n",
                              readings.distLeftMm, _targetHeading);
            } else {
                // Right is blocked -> Turn Left (CCW = +90 degrees)
                _targetHeading = readings.headingDeg + 90.0f;
                Serial.printf("[NAV] Obstacle on Right (%d mm). Turning LEFT to target %.1f deg\n",
                              readings.distRightMm, _targetHeading);
            }
            _stateTimer = millis();
            return;
        }
    }

    // Gyro-assisted Heading Hold Control (+headingError => steer CCW / Left: Right > Left)
    float headingError = _targetHeading - readings.headingDeg;
    _headingIntegral += headingError * dtSec;
    _headingIntegral = constrain(_headingIntegral, -20.0f, 20.0f);

    float correction = (Config::HEADING_KP * headingError) + (Config::HEADING_KI * _headingIntegral);
    correction = constrain(correction, -60.0f, 60.0f);

    int16_t speedLeft  = (int16_t)(_baseForwardSpeed - correction);
    int16_t speedRight = (int16_t)(_baseForwardSpeed + correction);

    _motors.setMotors(speedLeft, speedRight);
}

void NavigationController::handleBackup() {
    const SensorReadings& readings = _sensors.getReadings();
    bool rearBlocked = Config::TOF_FRONT_REAR_LAYOUT &&
                       (readings.distRearMm() < Config::TOF_CRITICAL_REAR_MM);

    if (!rearBlocked && (millis() - _stateTimer < 250)) {
        _motors.setMotors(-150, -150);
    } else {
        _motors.brake();
        _state = NAV_PIVOT_TURN;
        if (Config::TOF_FRONT_REAR_LAYOUT) {
            _pivotSign = -_pivotSign;
            _targetHeading = readings.headingDeg + (_pivotSign * 90.0f);
        } else {
            // REP-103: Left blocked -> CW (-90), Right blocked -> CCW (+90)
            _targetHeading = readings.headingDeg + (readings.distLeftMm < readings.distRightMm ? -90.0f : 90.0f);
        }
        _stateTimer = millis();
    }
}

void NavigationController::handlePivotTurn(const SensorReadings& readings) {
    float error = _targetHeading - readings.headingDeg;

    if (fabs(error) <= 3.0f || (millis() - _stateTimer > 2500)) {
        _motors.brake();
        _targetHeading = readings.headingDeg;
        _headingIntegral = 0.0f;
        _state = NAV_FORWARD;
        Serial.printf("[NAV] Turn complete. Resuming FORWARD at heading %.1f deg\n", _targetHeading);
        return;
    }

    // Consistent with REP-103 (+Z CCW): error > 0 rotates CCW (Left), error < 0 rotates CW (Right)
    if (error > 0) {
        _motors.setMotors(-(int16_t)Config::ROTATION_SPEED_PWM, (int16_t)Config::ROTATION_SPEED_PWM);
    } else {
        _motors.setMotors((int16_t)Config::ROTATION_SPEED_PWM, -(int16_t)Config::ROTATION_SPEED_PWM);
    }
}
