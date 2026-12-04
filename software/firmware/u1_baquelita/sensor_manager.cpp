#include "sensor_manager.h"

SensorManager::SensorManager()
    : _gyroZOffset(0.0f),
      _currentHeading(0.0f),
      _mpuReady(false),
      _tofFrontReady(false),
      _tofRearReady(false) {
    _readings = {
        Config::TOF_CLEAR_DEFAULT_MM,
        Config::TOF_CLEAR_DEFAULT_MM,
        0.0f,
        0.0f,
        7.40f,
        50,
        false,
        false
    };
}

void SensorManager::scanI2C0Bus() {
    Serial.print("[I2C0] Detected addresses:");
    uint8_t found = 0;
    for (uint8_t addr = 0x08; addr < 0x78; ++addr) {
        Wire.beginTransmission(addr);
        if (Wire.endTransmission() == 0) {
            Serial.printf(" 0x%02X", addr);
            found++;
        }
    }
    if (found == 0) {
        Serial.print(" NONE (check SDA=21/SCL=22 and 3.3V)");
    }
    Serial.println();
}

bool SensorManager::begin() {
    // 1. Initialize primary I2C0 sensor bus at 400 kHz
    Wire.begin(Config::PIN_I2C0_SDA, Config::PIN_I2C0_SCL, Config::I2C_FREQ);
    delay(50);

    // 2. Configure battery voltage sense ADC pin
    pinMode(Config::PIN_VBAT_ADC, INPUT);
    analogReadResolution(12);
    updateBatteryVoltage();

    // 3. Hardware reset of both ToF sensors via XSHUT pins
    pinMode(Config::PIN_XSHUT_LEFT, OUTPUT);
    pinMode(Config::PIN_XSHUT_RIGHT, OUTPUT);
    digitalWrite(Config::PIN_XSHUT_LEFT, LOW);
    digitalWrite(Config::PIN_XSHUT_RIGHT, LOW);
    delay(20);

    // 4. Initialize MPU6050
    _mpuReady = initMPU6050();
    if (!_mpuReady) {
        Serial.println("[ERROR] MPU6050 initialization failed at 0x68");
    } else {
        Serial.println("[OK] MPU6050 detected and configured (I2C0)");
    }

    // 5. Sequential Boot of Front ToF (Reassign address to 0x30)
    digitalWrite(Config::PIN_XSHUT_LEFT, HIGH);
    delay(20);
    _tofFrontReady = _tofLeft.begin(Config::ADDR_TOF_LEFT, false, &Wire);
    if (!_tofFrontReady) {
        Serial.printf("[ERROR] Front ToF (J5) failed at 0x%02X\n", Config::ADDR_TOF_LEFT);
    } else {
        Serial.printf("[OK] Front ToF (J5) initialized at 0x%02X\n", Config::ADDR_TOF_LEFT);
    }

    // 6. Sequential Boot of Rear ToF (Keep default address 0x29)
    digitalWrite(Config::PIN_XSHUT_RIGHT, HIGH);
    delay(20);
    _tofRearReady = _tofRight.begin(Config::ADDR_TOF_RIGHT, false, &Wire);
    if (!_tofRearReady) {
        Serial.printf("[ERROR] Rear ToF (J6) failed at 0x%02X\n", Config::ADDR_TOF_RIGHT);
    } else {
        Serial.printf("[OK] Rear ToF (J6) initialized at 0x%02X\n", Config::ADDR_TOF_RIGHT);
    }

    scanI2C0Bus();
    return _mpuReady && _tofFrontReady && _tofRearReady;
}

bool SensorManager::initMPU6050() {
    Wire.beginTransmission(Config::ADDR_MPU6050);
    Wire.write(0x75);
    if (Wire.endTransmission(false) != 0) return false;

    Wire.requestFrom(Config::ADDR_MPU6050, (uint8_t)1);
    if (!Wire.available()) return false;
    uint8_t whoAmI = Wire.read();
    if (whoAmI != 0x68 && whoAmI != 0x70 && whoAmI != 0x72) {
        Serial.printf("[WARN] Unexpected MPU6050 WHO_AM_I: 0x%02X\n", whoAmI);
    }

    // Wake up MPU6050 (PWR_MGMT_1 = 0x00)
    Wire.beginTransmission(Config::ADDR_MPU6050);
    Wire.write(0x6B);
    Wire.write(0x00);
    Wire.endTransmission();
    delay(10);

    // Digital Low Pass Filter ~42 Hz (CONFIG = 0x03)
    Wire.beginTransmission(Config::ADDR_MPU6050);
    Wire.write(0x1A);
    Wire.write(0x03);
    Wire.endTransmission();

    // Gyro Range +/- 500 deg/s (GYRO_CONFIG = 0x08 -> 65.5 LSB / deg/s)
    Wire.beginTransmission(Config::ADDR_MPU6050);
    Wire.write(0x1B);
    Wire.write(0x08);
    Wire.endTransmission();

    return true;
}

float SensorManager::readRawGyroZ() {
    Wire.beginTransmission(Config::ADDR_MPU6050);
    Wire.write(0x47);
    if (Wire.endTransmission(false) != 0) return 0.0f;

    Wire.requestFrom(Config::ADDR_MPU6050, (uint8_t)2);
    if (Wire.available() < 2) return 0.0f;

    int16_t rawZ = (Wire.read() << 8) | Wire.read();
    return (((float)rawZ) / 65.5f) * Config::GYRO_Z_SIGN;
}

void SensorManager::calibrateGyro(uint16_t samples) {
    Serial.println("[INFO] Calibrating MPU6050 gyro bias... KEEP ROBOT STILL");
    float sum = 0.0f;
    for (uint16_t i = 0; i < samples; ++i) {
        sum += readRawGyroZ();
        delay(5);
    }
    _gyroZOffset = sum / (float)samples;
    _currentHeading = 0.0f;
    _readings.headingDeg = 0.0f;
    Serial.printf("[OK] Gyro Z offset calibrated: %.3f deg/s\n", _gyroZOffset);
}

void SensorManager::updateBatteryVoltage() {
    uint32_t mv = analogReadMilliVolts(Config::PIN_VBAT_ADC);
    float rawV = ((float)mv / 1000.0f) * Config::VBAT_DIVIDER_RATIO;
    // Exponential low-pass smoothing to reject PWM ripple
    _readings.vbatVolts = (_readings.vbatVolts * 0.9f) + (rawV * 0.1f);
    float pct = ((_readings.vbatVolts - Config::VBAT_EMPTY_V) /
                 (Config::VBAT_FULL_V - Config::VBAT_EMPTY_V)) * 100.0f;
    _readings.vbatPercent = (uint8_t)constrain((int)pct, 0, 100);
}

void SensorManager::readToFDistance(Adafruit_VL53L0X& tof, bool ready, uint16_t& outMm, bool& outValid) {
    if (!ready) {
        outMm = Config::TOF_CLEAR_DEFAULT_MM;
        outValid = false;
        return;
    }

    // Zero-initialize struct so failed I2C transactions never expose uninitialized stack memory
    VL53L0X_RangingMeasurementData_t measure = {};
    measure.RangeStatus = 4;
    VL53L0X_Error err = tof.rangingTest(&measure, false);

    if (err != VL53L0X_ERROR_NONE) {
        outMm = Config::TOF_CLEAR_DEFAULT_MM;
        outValid = false;
        return;
    }

    if (measure.RangeStatus == 4) {
        // Out of range / open space (> ~2 m): treat as clear while flagging invalid close range
        outMm = Config::TOF_CLEAR_DEFAULT_MM;
        outValid = true;
        return;
    }

    if (measure.RangeMilliMeter <= Config::TOF_MAX_VALID_MM) {
        outMm = measure.RangeMilliMeter;
        outValid = true;
    } else {
        outMm = Config::TOF_CLEAR_DEFAULT_MM;
        outValid = true;
    }
}

void SensorManager::update(float dtSec) {
    // 1. Gyroscope reading & integration (+headingDeg = CCW / Left)
    float rawRate = _mpuReady ? readRawGyroZ() : 0.0f;
    float correctedRate = _mpuReady ? (rawRate - _gyroZOffset) : 0.0f;

    if (fabs(correctedRate) < 0.25f) {
        correctedRate = 0.0f;
    }

    _readings.yawRateDps = correctedRate;
    _currentHeading += correctedRate * dtSec;
    _readings.headingDeg = _currentHeading;

    // 2. Read Front (0x30) and Rear (0x29) VL53L0X sensors safely
    readToFDistance(_tofLeft, _tofFrontReady, _readings.distLeftMm, _readings.leftValid);
    readToFDistance(_tofRight, _tofRearReady, _readings.distRightMm, _readings.rightValid);

    // 3. Sample 2S battery divider
    updateBatteryVoltage();
}

void SensorManager::resetHeading() {
    _currentHeading = 0.0f;
    _readings.headingDeg = 0.0f;
}
