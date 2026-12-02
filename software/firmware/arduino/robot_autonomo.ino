/**
 * =========================================================================================
 * PROYECTO: Robot Movil Autonomo con Estabilizacion Inercial y Evasion Reactiva
 * ENTORNO: Arduino IDE / PlatformIO (C++) para ESP32 / ESP32-S3
 * 
 * Hardware:
 *   - ESP32 / ESP32-S3 (Xtensa 32-bit @ 240MHz, 3.3V)
 *   - Driver Motor: TB6612FNG (Doble puente H MOSFET)
 *   - Motores: 2x Motores TT (1:48), ruedas 65 mm
 *   - Sensor IMU: MPU6050 (Giroscopo eje Z para rumbo a 100 Hz)
 *   - Sensores ToF: 2x VL53L0X (Izquierda y Derecha, bus I2C)
 * =========================================================================================
 */

#include <Arduino.h>
#include <Wire.h>
#include <VL53L0X.h>

// =========================================================================================
// 1. ASIGNACION DE PINES (PINOUT)
// =========================================================================================
// Bus I2C compartido
#define PIN_I2C_SDA      21
#define PIN_I2C_SCL      22

// Pines de control XSHUT para direccionamiento dinamico I2C de los ToF
#define PIN_XSHUT_LEFT   18
#define PIN_XSHUT_RIGHT  19

// Driver TB6612FNG
#define PIN_TB6612_STBY  4   // HIGH = Activo, LOW = Standby
#define PIN_MOTOR_L_IN1  25  // Sentido motor Izquierdo
#define PIN_MOTOR_L_IN2  26
#define PIN_MOTOR_L_PWM  27  // PWM velocidad Izquierda

#define PIN_MOTOR_R_IN1  14  // Sentido motor Derecho
#define PIN_MOTOR_R_IN2  12
#define PIN_MOTOR_R_PWM  13  // PWM velocidad Derecha

// Direcciones I2C
#define MPU6050_ADDR         0x68
#define VL53L0X_ADDR_LEFT    0x30
#define VL53L0X_ADDR_RIGHT   0x31

// =========================================================================================
// 2. CONFIGURACION PWM (LEDC HARDWARE A 20 kHz)
// =========================================================================================
#define PWM_FREQ         20000 // 20 kHz (elimina zumbido audible en motores TT)
#define PWM_RESOLUTION   8     // 8 bits de resolucion: 0 a 255
#define PWM_CH_LEFT      0     // Canal LEDC izquierdo
#define PWM_CH_RIGHT     1     // Canal LEDC derecho

#define BASE_PWM         160   // Velocidad crucero nominal (0-255)
#define MIN_PWM          110   // Voltaje minimo para superar zona muerta mecanica
#define MAX_PWM          255

// =========================================================================================
// 3. PARAMETROS DE CONTROL Y UMBRALES
// =========================================================================================
#define DIST_CRITICAL_MM 80    // Umbral de frenado electronico de emergencia (< 80 mm)
#define DIST_BRAKE_MM    180   // Umbral de zona de frenado reactivo (< 180 mm)
#define TIME_REVERSE_MS  250   // Tiempo de retroceso activo de seguridad (250 ms)
#define TURN_TOLERANCE_DEG 3.0 // Tolerancia angular para finalizar giro pivote (+/- 3 deg)

// Ganancias del Controlador PI para Heading Hold (Mantenimiento de rumbo rectilineo)
float Kp = 3.2f;
float Ki = 0.08f;
float integral_error = 0.0f;
#define INTEGRAL_MAX 60.0f    // Anti-windup clamp

// =========================================================================================
// 4. MAQUINA DE ESTADOS FINITA (FSM)
// =========================================================================================
enum RobotState {
    STATE_CALIBRATION,
    STATE_FORWARD_HOLD,
    STATE_EMERGENCY_BRAKE,
    STATE_SAFETY_REVERSE,
    STATE_DECIDE_TURN,
    STATE_PIVOT_TURN
};

RobotState currentState = STATE_CALIBRATION;

// =========================================================================================
// 5. VARIABLES GLOBALES DE SENSORES Y NAVEGACION
// =========================================================================================
VL53L0X sensorLeft;
VL53L0X sensorRight;
bool sensorLeftOk = false;
bool sensorRightOk = false;

uint16_t distLeftMm  = 2000;
uint16_t distRightMm = 2000;

// IMU MPU6050
float gyroZ_offset = 0.0f;
float current_yaw = 0.0f;       // Angulo de orientacion acumulado (grados)
float current_omega_z = 0.0f;   // Velocidad angular en Z (grados/s)
float target_heading = 0.0f;    // Rumbo deseado
float target_turn_angle = 0.0f; // Objetivo angular en giro

// Temporizadores para bucles deterministicos
unsigned long lastImuTimeUs = 0;
unsigned long lastTelemetryMs = 0;
unsigned long stateTimerMs = 0;

int pwmL_applied = 0;
int pwmR_applied = 0;

// =========================================================================================
// 6. FUNCIONES DE ACCIONAMIENTO DE MOTORES (TB6612FNG)
// =========================================================================================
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

    // Habilitar driver TB6612FNG
    digitalWrite(PIN_TB6612_STBY, HIGH);
}

// Frenado electronico activo (Active Braking cortocircuitando terminales del motor)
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

// Detencion libre (Standby / Coast)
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

// Control diferencial de motores hacia adelante
void driveDifferential(int leftSpeed, int rightSpeed) {
    leftSpeed = constrain(leftSpeed, -255, 255);
    rightSpeed = constrain(rightSpeed, -255, 255);

    // Motor Izquierdo
    if (leftSpeed >= 0) {
        digitalWrite(PIN_MOTOR_L_IN1, HIGH);
        digitalWrite(PIN_MOTOR_L_IN2, LOW);
        setMotorPWM(PIN_MOTOR_L_PWM, PWM_CH_LEFT, leftSpeed);
    } else {
        digitalWrite(PIN_MOTOR_L_IN1, LOW);
        digitalWrite(PIN_MOTOR_L_IN2, HIGH);
        setMotorPWM(PIN_MOTOR_L_PWM, PWM_CH_LEFT, -leftSpeed);
    }

    // Motor Derecho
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

// =========================================================================================
// 7. SENSOR MPU6050 (DIRECT ACCES VIA I2C)
// =========================================================================================
void initMPU6050() {
    Wire.beginTransmission(MPU6050_ADDR);
    Wire.write(0x6B); // Registro PWR_MGMT_1
    Wire.write(0x00); // Despertar MPU6050 (reloj interno 8MHz)
    Wire.endTransmission(true);

    Wire.beginTransmission(MPU6050_ADDR);
    Wire.write(0x1B); // Registro GYRO_CONFIG
    Wire.write(0x08); // Rango +/- 500 deg/s (sensibilidad: 65.5 LSB/(deg/s))
    Wire.endTransmission(true);
}

float readGyroZ() {
    Wire.beginTransmission(MPU6050_ADDR);
    Wire.write(0x47); // Registro GYRO_ZOUT_H
    Wire.endTransmission(false);
    Wire.requestFrom((uint8_t)MPU6050_ADDR, (uint8_t)2, (uint8_t)true);

    if (Wire.available() >= 2) {
        int16_t rawZ = (Wire.read() << 8) | Wire.read();
        return ((float)rawZ) / 65.5f; // Conversion a grados/segundo
    }
    return 0.0f;
}

void calibrateMPU6050() {
    Serial.println("[CALIB] Iniciando calibracion de MPU6050 en reposo (2 segundos)...");
    float sum = 0.0f;
    int samples = 200;
    for (int i = 0; i < samples; i++) {
        sum += readGyroZ();
        delay(10); // Muestreo a 100 Hz
    }
    gyroZ_offset = sum / (float)samples;
    Serial.printf("[CALIB] Bias Gyro Z calculado: %.3f deg/s\n", gyroZ_offset);
}

// =========================================================================================
// 8. SENSORES ToF VL53L0X (DIRECCIONAMIENTO DINAMICO I2C)
// =========================================================================================
void setupVL53L0X() {
    pinMode(PIN_XSHUT_LEFT, OUTPUT);
    pinMode(PIN_XSHUT_RIGHT, OUTPUT);

    // Apagar ambos sensores por hardware
    digitalWrite(PIN_XSHUT_LEFT, LOW);
    digitalWrite(PIN_XSHUT_RIGHT, LOW);
    delay(20);

    // 1. Iniciar sensor Izquierdo
    digitalWrite(PIN_XSHUT_LEFT, HIGH);
    delay(15);
    sensorLeft.setBus(&Wire);
    if (!sensorLeft.init()) {
        Serial.println("[ERROR] Falla al inicializar VL53L0X Izquierdo!");
    } else {
        sensorLeft.setAddress(VL53L0X_ADDR_LEFT);
        sensorLeft.setTimeout(50);
        sensorLeft.startContinuous(30); // Mediciones continuas cada 30 ms
        sensorLeftOk = true;
        Serial.printf("[INIT] VL53L0X Izquierdo asignado a 0x%02X\n", VL53L0X_ADDR_LEFT);
    }

    // 2. Iniciar sensor Derecho
    digitalWrite(PIN_XSHUT_RIGHT, HIGH);
    delay(15);
    sensorRight.setBus(&Wire);
    if (!sensorRight.init()) {
        Serial.println("[ERROR] Falla al inicializar VL53L0X Derecho!");
    } else {
        sensorRight.setAddress(VL53L0X_ADDR_RIGHT);
        sensorRight.setTimeout(50);
        sensorRight.startContinuous(30);
        sensorRightOk = true;
        Serial.printf("[INIT] VL53L0X Derecho asignado a 0x%02X\n", VL53L0X_ADDR_RIGHT);
    }
}

void updateSensors() {
    if (sensorLeftOk && (sensorLeft.readReg(VL53L0X::RESULT_INTERRUPT_STATUS) & 0x07) != 0) {
        uint16_t l = sensorLeft.readRangeContinuousMillimeters();
        if (!sensorLeft.timeoutOccurred()) {
            distLeftMm = (l >= 20 && l < 8190) ? l : 2000;
        }
    }
    if (sensorRightOk && (sensorRight.readReg(VL53L0X::RESULT_INTERRUPT_STATUS) & 0x07) != 0) {
        uint16_t r = sensorRight.readRangeContinuousMillimeters();
        if (!sensorRight.timeoutOccurred()) {
            distRightMm = (r >= 20 && r < 8190) ? r : 2000;
        }
    }
}

// =========================================================================================
// 9. EMISION DE TELEMETRIA (50 Hz / 20 ms)
// =========================================================================================
const char* getStateName(RobotState st) {
    switch (st) {
        case STATE_CALIBRATION:     return "CALIB";
        case STATE_FORWARD_HOLD:    return "FWD_HOLD";
        case STATE_EMERGENCY_BRAKE: return "EMG_BRAKE";
        case STATE_SAFETY_REVERSE:  return "REVERSE";
        case STATE_DECIDE_TURN:     return "DECIDE_TURN";
        case STATE_PIVOT_TURN:      return "PIVOT_TURN";
        default:                    return "UNKNOWN";
    }
}

void sendTelemetry() {
    // Formato CSV optimizado para visualizador / Serial Plotter
    Serial.printf("$TELEM,%lu,%s,%.2f,%.2f,%u,%u,%d,%d\n",
                  millis(),
                  getStateName(currentState),
                  current_yaw,
                  current_omega_z,
                  distLeftMm,
                  distRightMm,
                  pwmL_applied,
                  pwmR_applied);
}

// =========================================================================================
// 10. SETUP & LOOP PRINCIPAL
// =========================================================================================
void setup() {
    Serial.begin(115200);
    delay(500);
    Serial.println("\n=== INICIALIZANDO ROBOT MOVIL AUTONOMO (ESP32) ===");

    // Inicializar I2C
    Wire.begin(PIN_I2C_SDA, PIN_I2C_SCL, 400000); // Fast Mode 400 kHz

    // Inicializar actuadores
    setupMotors();
    coastMotors();

    // Inicializar sensores
    initMPU6050();
    setupVL53L0X();

    // Calibracion inicial de 2 segundos
    calibrateMPU6050();

    lastImuTimeUs = micros();
    lastTelemetryMs = millis();
    currentState = STATE_FORWARD_HOLD;
    target_heading = 0.0f;
    current_yaw = 0.0f;
    integral_error = 0.0f;
    Serial.println("[SYSTEM] Calibracion completa. Entrando en navegacion autonoma...");
}

void loop() {
    unsigned long nowUs = micros();
    unsigned long nowMs = millis();

    // -------------------------------------------------------------------------------------
    // A. Bucle Inercial a 100 Hz (dt = 10 ms): Integracion Gyro Z
    // -------------------------------------------------------------------------------------
    if (nowUs - lastImuTimeUs >= 10000) {
        float dt = (float)(nowUs - lastImuTimeUs) / 1000000.0f;
        lastImuTimeUs = nowUs;

        float omega = readGyroZ() - gyroZ_offset;
        current_omega_z = omega;
        current_yaw += omega * dt; // Integracion trapezoidal / rectangular
    }

    // Actualizar lecturas de distancia ToF
    updateSensors();

    // -------------------------------------------------------------------------------------
    // B. Maquina de Estados Finita (FSM)
    // -------------------------------------------------------------------------------------
    switch (currentState) {

        case STATE_FORWARD_HOLD: {
            // Evaluacion de obstaculos
            if (distLeftMm < DIST_CRITICAL_MM || distRightMm < DIST_CRITICAL_MM) {
                // Parada de Emergencia Critica (< 80 mm)
                activeBrake();
                stateTimerMs = nowMs;
                currentState = STATE_EMERGENCY_BRAKE;
                break;
            } else if (distLeftMm < DIST_BRAKE_MM || distRightMm < DIST_BRAKE_MM) {
                // Zona de frenado reactivo (< 180 mm)
                activeBrake();
                currentState = STATE_DECIDE_TURN;
                break;
            }

            // Mantenimiento de rumbo rectilineo (Heading Hold con Controlador PI)
            float error_heading = target_heading - current_yaw;
            integral_error += error_heading * 0.01f;
            integral_error = constrain(integral_error, -INTEGRAL_MAX, INTEGRAL_MAX);

            float correction = (Kp * error_heading) + (Ki * integral_error);

            int pwmLeft  = constrain((int)(BASE_PWM - correction), MIN_PWM, MAX_PWM);
            int pwmRight = constrain((int)(BASE_PWM + correction), MIN_PWM, MAX_PWM);

            driveDifferential(pwmLeft, pwmRight);
            break;
        }

        case STATE_EMERGENCY_BRAKE: {
            // Frenado electronico activo por 50 ms antes de retroceder
            activeBrake();
            if (nowMs - stateTimerMs >= 50) {
                stateTimerMs = nowMs;
                currentState = STATE_SAFETY_REVERSE;
            }
            break;
        }

        case STATE_SAFETY_REVERSE: {
            // Retroceso de seguridad por 250 ms exactos (especificado en PDF)
            driveDifferential(-BASE_PWM, -BASE_PWM);
            if (nowMs - stateTimerMs >= TIME_REVERSE_MS) {
                activeBrake();
                currentState = STATE_DECIDE_TURN;
            }
            break;
        }

        case STATE_DECIDE_TURN: {
            activeBrake();
            // Comparar distancias para girar hacia el lado mas despejado
            bool turnLeft = (distLeftMm > distRightMm);
            float turnDelta = turnLeft ? 90.0f : -90.0f;

            target_turn_angle = current_yaw + turnDelta;
            stateTimerMs = nowMs;
            currentState = STATE_PIVOT_TURN;
            break;
        }

        case STATE_PIVOT_TURN: {
            float turnError = target_turn_angle - current_yaw;

            // Giro pivote sobre su propio eje monitoreado por el giroscopo
            if (turnError > 0.0f) {
                // Giro Antihorario (Izquierda)
                driveDifferential(-BASE_PWM, BASE_PWM);
            } else {
                // Giro Horario (Derecha)
                driveDifferential(BASE_PWM, -BASE_PWM);
            }

            // Condicion de parada: dentro de la tolerancia angular
            if (fabs(turnError) <= TURN_TOLERANCE_DEG || (nowMs - stateTimerMs > 2500)) {
                activeBrake();
                delay(30); // Asentar inercia mecanica
                target_heading = current_yaw; // Nuevo rumbo de referencia
                integral_error = 0.0f;        // Reset acumulador integral
                currentState = STATE_FORWARD_HOLD;
            }
            break;
        }

        default:
            currentState = STATE_FORWARD_HOLD;
            break;
    }

    // -------------------------------------------------------------------------------------
    // C. Telemetria a 50 Hz (cada 20 ms)
    // -------------------------------------------------------------------------------------
    if (nowMs - lastTelemetryMs >= 20) {
        lastTelemetryMs = nowMs;
        sendTelemetry();
    }
}
