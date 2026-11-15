/**
 * =========================================================================================
 * PROYECTO: Robot Movil Autonomo con Estabilizacion Inercial y Evasion Reactiva
 * INTEGRACION: Modulo de Vision YOLO (Linux) + Subsumption Architecture
 * ENTORNO: Arduino IDE / PlatformIO (C++) para ESP32 / ESP32-S3
 * =========================================================================================
 * Copia sincronizada de arduino/robot_autonomo_yolo.ino para ejecucion directa.
 */

#include <Arduino.h>
#include <Wire.h>
#include <VL53L0X.h>

#define PIN_I2C_SDA      21
#define PIN_I2C_SCL      22

#define PIN_XSHUT_LEFT   18
#define PIN_XSHUT_RIGHT  19

#define PIN_TB6612_STBY  4
#define PIN_MOTOR_L_IN1  25
#define PIN_MOTOR_L_IN2  26
#define PIN_MOTOR_L_PWM  27

#define PIN_MOTOR_R_IN1  14
#define PIN_MOTOR_R_IN2  12
#define PIN_MOTOR_R_PWM  13

#define MPU6050_ADDR         0x68
#define VL53L0X_ADDR_LEFT    0x30
#define VL53L0X_ADDR_RIGHT   0x31

#define PWM_FREQ         20000
#define PWM_RESOLUTION   8
#define PWM_CH_LEFT      0
#define PWM_CH_RIGHT     1

#define BASE_PWM         160
#define MIN_PWM          110
#define MAX_PWM          255

#define DIST_CRITICAL_MM 80
#define DIST_BRAKE_MM    180
#define TIME_REVERSE_MS  250
#define TURN_TOLERANCE_DEG 3.0

float Kp = 3.2f;
float Ki = 0.08f;
float integral_error = 0.0f;
#define INTEGRAL_MAX 60.0f

enum RobotState {
    STATE_CALIBRATION,
    STATE_FORWARD_HOLD,
    STATE_YOLO_TRACKING,
    STATE_EMERGENCY_BRAKE,
    STATE_SAFETY_REVERSE,
    STATE_DECIDE_TURN,
    STATE_PIVOT_TURN
};

RobotState currentState = STATE_CALIBRATION;

VL53L0X sensorLeft;
VL53L0X sensorRight;

uint16_t distLeftMm  = 9999;
uint16_t distRightMm = 9999;

float gyroZ_offset = 0.0f;
float current_yaw = 0.0f;
float current_omega_z = 0.0f;
float target_heading = 0.0f;
float target_turn_angle = 0.0f;

unsigned long lastImuTimeUs = 0;
unsigned long lastTelemetryMs = 0;
unsigned long stateTimerMs = 0;
unsigned long lastYoloPacketMs = 0;

int pwmL_applied = 0;
int pwmR_applied = 0;

int yolo_cmd_linear = 0;
int yolo_cmd_steer  = 0;
bool yolo_target_detected = false;

char rxBuffer[64];
uint8_t rxIndex = 0;

void setMotorPWM(uint8_t pin, uint8_t channel, int value) {
    value = constrain(value, 0, 255);
#if ESP_ARDUINO_VERSION >= ESP_ARDUINO_VERSION_VAL(3, 0, 0)
    ledcWrite(pin, value);
#else
    ledcWrite(channel, value);
#endif
}

void setupMotors() {
    pinMode(PIN_TB6612_STBY, OUTPUT);
    pinMode(PIN_MOTOR_L_IN1, OUTPUT);
    pinMode(PIN_MOTOR_L_IN2, OUTPUT);
    pinMode(PIN_MOTOR_R_IN1, OUTPUT);
    pinMode(PIN_MOTOR_R_IN2, OUTPUT);

#if ESP_ARDUINO_VERSION >= ESP_ARDUINO_VERSION_VAL(3, 0, 0)
    ledcAttach(PIN_MOTOR_L_PWM, PWM_FREQ, PWM_RESOLUTION);
    ledcAttach(PIN_MOTOR_R_PWM, PWM_FREQ, PWM_RESOLUTION);
#else
    ledcSetup(PWM_CH_LEFT, PWM_FREQ, PWM_RESOLUTION);
    ledcAttachPin(PIN_MOTOR_L_PWM, PWM_CH_LEFT);
    ledcSetup(PWM_CH_RIGHT, PWM_FREQ, PWM_RESOLUTION);
    ledcAttachPin(PIN_MOTOR_R_PWM, PWM_CH_RIGHT);
#endif

    digitalWrite(PIN_TB6612_STBY, HIGH);
}

void activeBrake() {
    digitalWrite(PIN_MOTOR_L_IN1, HIGH);
    digitalWrite(PIN_MOTOR_L_IN2, HIGH);
    setMotorPWM(PIN_MOTOR_L_PWM, PWM_CH_LEFT, 255);

    digitalWrite(PIN_MOTOR_R_IN1, HIGH);
    digitalWrite(PIN_MOTOR_R_IN2, HIGH);
    setMotorPWM(PIN_MOTOR_R_PWM, PWM_CH_RIGHT, 255);

    pwmL_applied = 0;
    pwmR_applied = 0;
}

void coastMotors() {
    digitalWrite(PIN_MOTOR_L_IN1, LOW);
    digitalWrite(PIN_MOTOR_L_IN2, LOW);
    setMotorPWM(PIN_MOTOR_L_PWM, PWM_CH_LEFT, 0);

    digitalWrite(PIN_MOTOR_R_IN1, LOW);
    digitalWrite(PIN_MOTOR_R_IN2, LOW);
    setMotorPWM(PIN_MOTOR_R_PWM, PWM_CH_RIGHT, 0);

    pwmL_applied = 0;
    pwmR_applied = 0;
}

void driveDifferential(int leftSpeed, int rightSpeed) {
    leftSpeed = constrain(leftSpeed, -255, 255);
    rightSpeed = constrain(rightSpeed, -255, 255);

    if (leftSpeed >= 0) {
        digitalWrite(PIN_MOTOR_L_IN1, HIGH);
        digitalWrite(PIN_MOTOR_L_IN2, LOW);
        setMotorPWM(PIN_MOTOR_L_PWM, PWM_CH_LEFT, leftSpeed);
    } else {
        digitalWrite(PIN_MOTOR_L_IN1, LOW);
        digitalWrite(PIN_MOTOR_L_IN2, HIGH);
        setMotorPWM(PIN_MOTOR_L_PWM, PWM_CH_LEFT, -leftSpeed);
    }

    if (rightSpeed >= 0) {
        digitalWrite(PIN_MOTOR_R_IN1, HIGH);
        digitalWrite(PIN_MOTOR_R_IN2, LOW);
        setMotorPWM(PIN_MOTOR_R_PWM, PWM_CH_RIGHT, rightSpeed);
    } else {
        digitalWrite(PIN_MOTOR_R_IN1, LOW);
        digitalWrite(PIN_MOTOR_R_IN2, HIGH);
        setMotorPWM(PIN_MOTOR_R_PWM, PWM_CH_RIGHT, -rightSpeed);
    }

    pwmL_applied = leftSpeed;
    pwmR_applied = rightSpeed;
}

void initMPU6050() {
    Wire.beginTransmission(MPU6050_ADDR);
    Wire.write(0x6B);
    Wire.write(0x00);
    Wire.endTransmission(true);

    Wire.beginTransmission(MPU6050_ADDR);
    Wire.write(0x1B);
    Wire.write(0x08);
    Wire.endTransmission(true);
}

float readGyroZ() {
    Wire.beginTransmission(MPU6050_ADDR);
    Wire.write(0x47);
    Wire.endTransmission(false);
    Wire.requestFrom((uint8_t)MPU6050_ADDR, (uint8_t)2, (uint8_t)true);

    if (Wire.available() >= 2) {
        int16_t rawZ = (Wire.read() << 8) | Wire.read();
        return ((float)rawZ) / 65.5f;
    }
    return 0.0f;
}

void calibrateMPU6050() {
    float sum = 0.0f;
    int samples = 200;
    for (int i = 0; i < samples; i++) {
        sum += readGyroZ();
        delay(10);
    }
    gyroZ_offset = sum / (float)samples;
}

void setupVL53L0X() {
    pinMode(PIN_XSHUT_LEFT, OUTPUT);
    pinMode(PIN_XSHUT_RIGHT, OUTPUT);

    digitalWrite(PIN_XSHUT_LEFT, LOW);
    digitalWrite(PIN_XSHUT_RIGHT, LOW);
    delay(20);

    digitalWrite(PIN_XSHUT_LEFT, HIGH);
    delay(15);
    sensorLeft.setBus(&Wire);
    if (sensorLeft.init()) {
        sensorLeft.setAddress(VL53L0X_ADDR_LEFT);
        sensorLeft.setTimeout(50);
        sensorLeft.startContinuous(30);
    }

    digitalWrite(PIN_XSHUT_RIGHT, HIGH);
    delay(15);
    sensorRight.setBus(&Wire);
    if (sensorRight.init()) {
        sensorRight.setAddress(VL53L0X_ADDR_RIGHT);
        sensorRight.setTimeout(50);
        sensorRight.startContinuous(30);
    }
}

void updateSensors() {
    uint16_t l = sensorLeft.readRangeContinuousMillimeters();
    if (!sensorLeft.timeoutOccurred() && l < 8190) {
        distLeftMm = l;
    }
    uint16_t r = sensorRight.readRangeContinuousMillimeters();
    if (!sensorRight.timeoutOccurred() && r < 8190) {
        distRightMm = r;
    }
}

void parseSerialCommands() {
    while (Serial.available() > 0) {
        char c = Serial.read();
        if (c == '\n' || c == '\r') {
            rxBuffer[rxIndex] = '\0';
            if (rxIndex > 0) {
                if (strncmp(rxBuffer, "$YOLO,", 6) == 0) {
                    int lin = 0, str = 0, det = 0;
                    if (sscanf(rxBuffer + 6, "%d,%d,%d", &lin, &str, &det) == 3) {
                        yolo_cmd_linear = lin;
                        yolo_cmd_steer  = str;
                        yolo_target_detected = (det == 1);
                        lastYoloPacketMs = millis();
                    }
                }
            }
            rxIndex = 0;
        } else {
            if (rxIndex < sizeof(rxBuffer) - 1) {
                rxBuffer[rxIndex++] = c;
            } else {
                rxIndex = 0;
            }
        }
    }
}

const char* getStateName(RobotState st) {
    switch (st) {
        case STATE_CALIBRATION:     return "CALIB";
        case STATE_FORWARD_HOLD:    return "FWD_HOLD";
        case STATE_YOLO_TRACKING:   return "YOLO_TRACK";
        case STATE_EMERGENCY_BRAKE: return "EMG_BRAKE";
        case STATE_SAFETY_REVERSE:  return "REVERSE";
        case STATE_DECIDE_TURN:     return "DECIDE_TURN";
        case STATE_PIVOT_TURN:      return "PIVOT_TURN";
        default:                    return "UNKNOWN";
    }
}

void sendTelemetry() {
    Serial.printf("$TELEM,%lu,%s,%.2f,%.2f,%u,%u,%d,%d,%d\n",
                  millis(),
                  getStateName(currentState),
                  current_yaw,
                  current_omega_z,
                  distLeftMm,
                  distRightMm,
                  pwmL_applied,
                  pwmR_applied,
                  yolo_target_detected ? 1 : 0);
}

void setup() {
    Serial.begin(115200);
    delay(500);

    Wire.begin(PIN_I2C_SDA, PIN_I2C_SCL, 400000);

    setupMotors();
    coastMotors();

    initMPU6050();
    setupVL53L0X();

    calibrateMPU6050();

    lastImuTimeUs = micros();
    lastTelemetryMs = millis();
    lastYoloPacketMs = 0;
    currentState = STATE_FORWARD_HOLD;
    target_heading = 0.0f;
    current_yaw = 0.0f;
    integral_error = 0.0f;
}

void loop() {
    unsigned long nowUs = micros();
    unsigned long nowMs = millis();

    if (nowUs - lastImuTimeUs >= 10000) {
        float dt = (float)(nowUs - lastImuTimeUs) / 1000000.0f;
        lastImuTimeUs = nowUs;

        float omega = readGyroZ() - gyroZ_offset;
        current_omega_z = omega;
        current_yaw += omega * dt;
    }

    updateSensors();
    parseSerialCommands();

    if (currentState != STATE_EMERGENCY_BRAKE && currentState != STATE_SAFETY_REVERSE && currentState != STATE_PIVOT_TURN) {
        if (distLeftMm < DIST_CRITICAL_MM || distRightMm < DIST_CRITICAL_MM) {
            activeBrake();
            stateTimerMs = nowMs;
            currentState = STATE_EMERGENCY_BRAKE;
        } else if (distLeftMm < DIST_BRAKE_MM || distRightMm < DIST_BRAKE_MM) {
            activeBrake();
            currentState = STATE_DECIDE_TURN;
        }
    }

    switch (currentState) {
        case STATE_FORWARD_HOLD: {
            if (yolo_target_detected && (nowMs - lastYoloPacketMs < 800)) {
                currentState = STATE_YOLO_TRACKING;
                break;
            }

            float error_heading = target_heading - current_yaw;
            integral_error += error_heading * 0.01f;
            integral_error = constrain(integral_error, -INTEGRAL_MAX, INTEGRAL_MAX);

            float correction = (Kp * error_heading) + (Ki * integral_error);
            int pwmLeft  = constrain((int)(BASE_PWM - correction), MIN_PWM, MAX_PWM);
            int pwmRight = constrain((int)(BASE_PWM + correction), MIN_PWM, MAX_PWM);

            driveDifferential(pwmLeft, pwmRight);
            break;
        }

        case STATE_YOLO_TRACKING: {
            if (nowMs - lastYoloPacketMs > 800 || !yolo_target_detected) {
                coastMotors();
                target_heading = current_yaw;
                integral_error = 0.0f;
                currentState = STATE_FORWARD_HOLD;
                break;
            }

            int leftPwm  = yolo_cmd_linear + yolo_cmd_steer;
            int rightPwm = yolo_cmd_linear - yolo_cmd_steer;

            driveDifferential(leftPwm, rightPwm);
            target_heading = current_yaw;
            break;
        }

        case STATE_EMERGENCY_BRAKE: {
            activeBrake();
            if (nowMs - stateTimerMs >= 50) {
                stateTimerMs = nowMs;
                currentState = STATE_SAFETY_REVERSE;
            }
            break;
        }

        case STATE_SAFETY_REVERSE: {
            driveDifferential(-BASE_PWM, -BASE_PWM);
            if (nowMs - stateTimerMs >= TIME_REVERSE_MS) {
                activeBrake();
                currentState = STATE_DECIDE_TURN;
            }
            break;
        }

        case STATE_DECIDE_TURN: {
            activeBrake();
            bool turnLeft = (distLeftMm > distRightMm);
            float turnDelta = turnLeft ? 90.0f : -90.0f;

            target_turn_angle = current_yaw + turnDelta;
            stateTimerMs = nowMs;
            currentState = STATE_PIVOT_TURN;
            break;
        }

        case STATE_PIVOT_TURN: {
            float turnError = target_turn_angle - current_yaw;
            if (turnError > 0.0f) {
                driveDifferential(-BASE_PWM, BASE_PWM);
            } else {
                driveDifferential(BASE_PWM, -BASE_PWM);
            }

            if (fabs(turnError) <= TURN_TOLERANCE_DEG || (nowMs - stateTimerMs > 2500)) {
                activeBrake();
                delay(30);
                target_heading = current_yaw;
                integral_error = 0.0f;
                currentState = STATE_FORWARD_HOLD;
            }
            break;
        }

        default:
            currentState = STATE_FORWARD_HOLD;
            break;
    }

    if (nowMs - lastTelemetryMs >= 20) {
        lastTelemetryMs = nowMs;
        sendTelemetry();
    }
}
