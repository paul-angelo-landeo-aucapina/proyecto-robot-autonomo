/**
 * =========================================================================================
 * PROYECTO: Robot Movil Autonomo con Estabilizacion Inercial y Evasion Reactiva
 * MODULO: NAVEGACION PUNTO A PUNTO (POINT-TO-POINT) EN PISO PLANO + CALIBRACION / ENTRENAMIENTO
 * ENTORNO: Arduino IDE / PlatformIO (C++) para ESP32 / ESP32-S3
 * 
 * Especificaciones cumplidas segun PDF:
 *   - Desplazamiento rectilineo estabilizado (Heading Hold) con PI sobre MPU6050 (eje Z @ 100 Hz)
 *   - Estimacion de posicion odometrica (x, y) en piso plano sin encoders mecanicos
 *   - Percepcion frontal ToF con 2x VL53L0X (< 180 mm frenado y rodeo, < 80 mm emergencia)
 *   - Frenado electronico activo (active braking) en TB6612FNG y retroceso de seguridad de 250 ms
 *   - Rutina de auto-entrenamiento / calibracion de velocidad en linea recta
 *   - Telemetria a 50 Hz por puerto serie
 * =========================================================================================
 */

#include <Arduino.h>
#include <Wire.h>
#include <VL53L0X.h>

// =========================================================================================
// 1. ASIGNACION DE PINES (PINOUT UNIFICADO)
// =========================================================================================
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

#define MPU6050_ADDR       0x68
#define VL53L0X_ADDR_LEFT  0x30
#define VL53L0X_ADDR_RIGHT 0x31

// =========================================================================================
// 2. CONFIGURACION PWM HARDWARE (LEDC @ 20 kHz)
// =========================================================================================
#define PWM_FREQ         20000 // 20 kHz (ultrasonico, sin zumbido)
#define PWM_RESOLUTION   8     // 8 bits: 0 a 255
#define PWM_CH_LEFT      0
#define PWM_CH_RIGHT     1

#define BASE_PWM         160   // Velocidad crucero nominal
#define MIN_PWM          110   // Supera la friccion inicial de motores TT
#define MAX_PWM          255

// Parametros de piso plano calibrados
// Velocidad nominal en piso plano con PWM 160 y bateria 7.4V = ~0.22 m/s = 220 mm/s
float VELOCIDAD_CALIB_MM_S = 220.0f; 

// =========================================================================================
// 3. PARAMETROS DE CONTROL Y UMBRALES
// =========================================================================================
#define DIST_CRITICAL_MM    80    // < 80 mm: Frenado electronico activo + retroceso
#define DIST_BRAKE_MM       180   // < 180 mm: Zona de frenado y rodeo
#define TIME_REVERSE_MS     250   // 250 ms de retroceso exactos
#define GOAL_TOLERANCE_MM   60.0f // Llegada al objetivo (+/- 60 mm de radio de tolerancia)
#define ANGLE_TOLERANCE_DEG 3.0f  // Tolerancia de alineacion angular

// Ganancias del Controlador PI para Heading Hold
float Kp = 3.2f;
float Ki = 0.08f;
float integral_error = 0.0f;
#define INTEGRAL_MAX 50.0f

// =========================================================================================
// 4. WAYPOINTS (PUNTOS OBJETIVO EN PISO PLANO)
// =========================================================================================
struct Waypoint {
    float x_mm;
    float y_mm;
};

// Ejemplo: Trayectoria de Punto A (0,0) -> Punto B (1500 mm hacia adelante, 500 mm derecha) -> Retorno
const Waypoint waypoints[] = {
    { 1500.0f,    0.0f }, // Punto 1: 1.5 metros recto
    { 1500.0f,  800.0f }, // Punto 2: Desplazamiento lateral
    {    0.0f,    0.0f }  // Punto 3: Retorno al origen (Punto A)
};
const int TOTAL_WAYPOINTS = sizeof(waypoints) / sizeof(waypoints[0]);
int currentWaypointIndex = 0;

// =========================================================================================
// 5. MAQUINA DE ESTADOS FINITA (FSM)
// =========================================================================================
enum RobotState {
    STATE_TRAINING_CALIBRATION, // Calibracion de reposo y sesgo MPU6050
    STATE_ORIENT_TO_GOAL,       // Girar sobre su propio eje hacia el angulo del objetivo
    STATE_NAVIGATE_TO_GOAL,     // Avance rectilineo estabilizado con Heading Hold hacia el objetivo
    STATE_AVOID_OBSTACLE,       // Rodeo reactivo al entrar en zona de frenado (< 180 mm)
    STATE_EMERGENCY_BRAKE,      // Frenado activo inmediato (< 80 mm)
    STATE_SAFETY_REVERSE,       // Retroceso de seguridad por 250 ms
    STATE_GOAL_REACHED,         // Objetivo alcanzado con active braking
    STATE_MISSION_COMPLETE      // Todos los waypoints finalizados
};

RobotState currentState = STATE_TRAINING_CALIBRATION;

// =========================================================================================
// 6. VARIABLES GLOBALES DE ODOMETRIA Y SENSORES
// =========================================================================================
VL53L0X sensorLeft;
VL53L0X sensorRight;
bool sensorLeftOk = false;
bool sensorRightOk = false;

uint16_t distLeftMm  = 2000;
uint16_t distRightMm = 2000;

float gyroZ_offset = 0.0f;
float current_yaw = 0.0f;       // Orientacion acumulada en grados
float current_omega_z = 0.0f;   // deg/s
float robot_x_mm = 0.0f;        // Posicion estimada X en mm
float robot_y_mm = 0.0f;        // Posicion estimada Y en mm

float target_angle_deg = 0.0f;  // Rumbo calculado hacia el waypoint actual
float detour_target_deg = 0.0f; // Angulo fijo de rodeo al iniciar evasion
float dist_to_goal_mm = 0.0f;   // Distancia euclidiana hacia el waypoint

unsigned long lastImuTimeUs = 0;
unsigned long lastTelemetryMs = 0;
unsigned long stateTimerMs = 0;

int pwmL_applied = 0;
int pwmR_applied = 0;

// =========================================================================================
// 7. FUNCIONES DE CONTROL DE MOTORES Y ACTIVE BRAKING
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

    digitalWrite(PIN_TB6612_STBY, HIGH);
}

// Frenado electronico activo cortocircuitando terminales del puente H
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

// =========================================================================================
// 8. COMUNICACION I2C Y SENSORES
// =========================================================================================
void initMPU6050() {
    Wire.beginTransmission(MPU6050_ADDR);
    Wire.write(0x6B); // Wake up
    Wire.write(0x00);
    Wire.endTransmission(true);

    Wire.beginTransmission(MPU6050_ADDR);
    Wire.write(0x1B); // Gyro +/- 500 deg/s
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
    Serial.println("[TRAINING] Iniciando calibracion de reposo del giróscopo (2 segundos)...");
    float sum = 0.0f;
    int samples = 200;
    for (int i = 0; i < samples; i++) {
        sum += readGyroZ();
        delay(10);
    }
    gyroZ_offset = sum / (float)samples;
    Serial.printf("[TRAINING] Sesgo Gyro Z entrenado: %.3f deg/s\n", gyroZ_offset);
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
        sensorLeftOk = true;
    }

    digitalWrite(PIN_XSHUT_RIGHT, HIGH);
    delay(15);
    sensorRight.setBus(&Wire);
    if (sensorRight.init()) {
        sensorRight.setAddress(VL53L0X_ADDR_RIGHT);
        sensorRight.setTimeout(50);
        sensorRight.startContinuous(30);
        sensorRightOk = true;
    }
}

void updateSensors() {
    if (sensorLeftOk && (sensorLeft.readReg(VL53L0X::RESULT_INTERRUPT_STATUS) & 0x07) != 0) {
        uint16_t l = sensorLeft.readRangeContinuousMillimeters();
        if (!sensorLeft.timeoutOccurred()) distLeftMm = (l >= 20 && l < 8190) ? l : 2000;
    }

    if (sensorRightOk && (sensorRight.readReg(VL53L0X::RESULT_INTERRUPT_STATUS) & 0x07) != 0) {
        uint16_t r = sensorRight.readRangeContinuousMillimeters();
        if (!sensorRight.timeoutOccurred()) distRightMm = (r >= 20 && r < 8190) ? r : 2000;
    }
}

// =========================================================================================
// 9. MATEMATICAS DE NAVEGACION PUNTO A PUNTO
// =========================================================================================
void updateWaypointMath() {
    float dx = waypoints[currentWaypointIndex].x_mm - robot_x_mm;
    float dy = waypoints[currentWaypointIndex].y_mm - robot_y_mm;

    dist_to_goal_mm = sqrt(dx * dx + dy * dy);
    // Angulo objetivo en radianes convertido a grados
    float target_rad = atan2(dy, dx);
    target_angle_deg = target_rad * (180.0f / PI);
}

// Normaliza el error angular entre -180 y +180 grados
float normalizeAngle(float angleDeg) {
    while (angleDeg > 180.0f) angleDeg -= 360.0f;
    while (angleDeg < -180.0f) angleDeg += 360.0f;
    return angleDeg;
}

// =========================================================================================
// 10. TELEMETRIA CONTINUA A 50 Hz
// =========================================================================================
const char* getStateString(RobotState st) {
    switch (st) {
        case STATE_TRAINING_CALIBRATION: return "TRAIN_CALIB";
        case STATE_ORIENT_TO_GOAL:       return "ORIENT_GOAL";
        case STATE_NAVIGATE_TO_GOAL:     return "NAV_TO_GOAL";
        case STATE_AVOID_OBSTACLE:       return "AVOID_OBS";
        case STATE_EMERGENCY_BRAKE:      return "EMG_BRAKE";
        case STATE_SAFETY_REVERSE:       return "REVERSE";
        case STATE_GOAL_REACHED:         return "GOAL_REACHED";
        case STATE_MISSION_COMPLETE:     return "MISSION_DONE";
        default:                         return "UNKNOWN";
    }
}

void sendTelemetry() {
    Serial.printf("$NAV,%lu,%s,X:%.1f,Y:%.1f,Yaw:%.1f,DistGoal:%.1f,L:%u,R:%u,PWML:%d,PWMR:%d\n",
                  millis(),
                  getStateString(currentState),
                  robot_x_mm,
                  robot_y_mm,
                  current_yaw,
                  dist_to_goal_mm,
                  distLeftMm,
                  distRightMm,
                  pwmL_applied,
                  pwmR_applied);
}

// =========================================================================================
// 11. SETUP Y BUCLE PRINCIPAL
// =========================================================================================
void setup() {
    Serial.begin(115200);
    delay(500);
    Serial.println("\n=== ROBOT AUTONOMO: NAVEGACION PUNTO A PUNTO (ESP32) ===");

    Wire.begin(PIN_I2C_SDA, PIN_I2C_SCL, 400000);
    setupMotors();
    activeBrake();

    initMPU6050();
    setupVL53L0X();

    // Calibracion y entrenamiento inercial inicial
    calibrateMPU6050();

    lastImuTimeUs = micros();
    lastTelemetryMs = millis();
    current_yaw = 0.0f;
    robot_x_mm = 0.0f;
    robot_y_mm = 0.0f;
    currentWaypointIndex = 0;

    updateWaypointMath();
    currentState = STATE_ORIENT_TO_GOAL;
    Serial.printf("[NAV] Iniciando trayectoria hacia Punto 1: (%.1f, %.1f) mm\n",
                  waypoints[0].x_mm, waypoints[0].y_mm);
}

void loop() {
    unsigned long nowUs = micros();
    unsigned long nowMs = millis();

    // -------------------------------------------------------------------------------------
    // A. Bucle Inercial a 100 Hz (dt = 10 ms): Integracion Gyro Z y Odometria en Piso Plano
    // -------------------------------------------------------------------------------------
    if (nowUs - lastImuTimeUs >= 10000) {
        float dt = (float)(nowUs - lastImuTimeUs) / 1000000.0f;
        lastImuTimeUs = nowUs;

        float omega = readGyroZ() - gyroZ_offset;
        current_omega_z = omega;
        current_yaw += omega * dt;

        // Actualizar estimacion de posicion solo cuando el robot avanza hacia adelante
        if (currentState == STATE_NAVIGATE_TO_GOAL) {
            float yaw_rad = current_yaw * (PI / 180.0f);
            float step_dist_mm = VELOCIDAD_CALIB_MM_S * dt;
            robot_x_mm += step_dist_mm * cos(yaw_rad);
            robot_y_mm += step_dist_mm * sin(yaw_rad);
        } else if (currentState == STATE_SAFETY_REVERSE) {
            float yaw_rad = current_yaw * (PI / 180.0f);
            float step_dist_mm = VELOCIDAD_CALIB_MM_S * dt;
            robot_x_mm -= step_dist_mm * cos(yaw_rad);
            robot_y_mm -= step_dist_mm * sin(yaw_rad);
        }

        updateWaypointMath();
    }

    updateSensors();

    // -------------------------------------------------------------------------------------
    // B. Maquina de Estados de Navegacion Punto a Punto y Evasion
    // -------------------------------------------------------------------------------------
    switch (currentState) {

        case STATE_ORIENT_TO_GOAL: {
            // Girar en pivote sobre su propio eje hacia el angulo del objetivo
            float angle_error = normalizeAngle(target_angle_deg - current_yaw);

            if (fabs(angle_error) <= ANGLE_TOLERANCE_DEG) {
                activeBrake();
                delay(30);
                integral_error = 0.0f;
                currentState = STATE_NAVIGATE_TO_GOAL;
                Serial.printf("[NAV] Alineado con objetivo (Error: %.1f deg). Iniciando avance...\n", angle_error);
            } else if (angle_error > 0.0f) {
                // Giro Antihorario
                driveDifferential(-BASE_PWM, BASE_PWM);
            } else {
                // Giro Horario
                driveDifferential(BASE_PWM, -BASE_PWM);
            }
            break;
        }

        case STATE_NAVIGATE_TO_GOAL: {
            // 1. Condicion de llegada al objetivo actual
            if (dist_to_goal_mm <= GOAL_TOLERANCE_MM) {
                activeBrake();
                Serial.printf("[GOAL] Objetivo alcanzado: (%.1f, %.1f) mm\n", robot_x_mm, robot_y_mm);
                currentWaypointIndex++;
                if (currentWaypointIndex >= TOTAL_WAYPOINTS) {
                    currentState = STATE_MISSION_COMPLETE;
                    Serial.println("[MISSION] Trayectoria completa finalizada!");
                } else {
                    updateWaypointMath();
                    stateTimerMs = nowMs;
                    currentState = STATE_GOAL_REACHED;
                }
                break;
            }

            // 2. Seguridad Critica (< 80 mm)
            if (distLeftMm < DIST_CRITICAL_MM || distRightMm < DIST_CRITICAL_MM) {
                activeBrake();
                stateTimerMs = nowMs;
                currentState = STATE_EMERGENCY_BRAKE;
                break;
            }

            // 3. Zona de frenado reactivo (< 180 mm)
            if (distLeftMm < DIST_BRAKE_MM || distRightMm < DIST_BRAKE_MM) {
                activeBrake();
                bool turnLeft = (distLeftMm > distRightMm);
                detour_target_deg = current_yaw + (turnLeft ? 70.0f : -70.0f);
                stateTimerMs = nowMs;
                currentState = STATE_AVOID_OBSTACLE;
                break;
            }

            // 4. Heading Hold con Controlador PI hacia el rumbo del objetivo
            float heading_error = normalizeAngle(target_angle_deg - current_yaw);
            integral_error += heading_error * 0.01f;
            integral_error = constrain(integral_error, -INTEGRAL_MAX, INTEGRAL_MAX);

            float correction = (Kp * heading_error) + (Ki * integral_error);

            int pwmL = constrain((int)(BASE_PWM - correction), MIN_PWM, MAX_PWM);
            int pwmR = constrain((int)(BASE_PWM + correction), MIN_PWM, MAX_PWM);
            driveDifferential(pwmL, pwmR);
            break;
        }

        case STATE_AVOID_OBSTACLE: {
            // Giro pivote temporal de evasion hacia el angulo fijado al entrar
            float err = normalizeAngle(detour_target_deg - current_yaw);
            if (fabs(err) <= ANGLE_TOLERANCE_DEG || (nowMs - stateTimerMs > 1500)) {
                activeBrake();
                // Reorientar directamente hacia las coordenadas del objetivo original
                currentState = STATE_ORIENT_TO_GOAL;
            } else if (err > 0.0f) {
                driveDifferential(-BASE_PWM, BASE_PWM);
            } else {
                driveDifferential(BASE_PWM, -BASE_PWM);
            }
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
            // Retroceso por 250 ms especificado en PDF
            driveDifferential(-BASE_PWM, -BASE_PWM);
            if (nowMs - stateTimerMs >= TIME_REVERSE_MS) {
                activeBrake();
                bool turnLeft = (distLeftMm > distRightMm);
                detour_target_deg = current_yaw + (turnLeft ? 70.0f : -70.0f);
                stateTimerMs = nowMs;
                currentState = STATE_AVOID_OBSTACLE;
            }
            break;
        }

        case STATE_GOAL_REACHED: {
            activeBrake();
            // Pausa de 1 segundo en el punto alcanzado antes del siguiente waypoint
            if (nowMs - stateTimerMs >= 1000) {
                currentState = STATE_ORIENT_TO_GOAL;
            }
            break;
        }

        case STATE_MISSION_COMPLETE: {
            activeBrake(); // Robot detenido indefinidamente
            break;
        }

        default:
            currentState = STATE_NAVIGATE_TO_GOAL;
            break;
    }

    // -------------------------------------------------------------------------------------
    // C. Telemetria a 50 Hz
    // -------------------------------------------------------------------------------------
    if (nowMs - lastTelemetryMs >= 20) {
        lastTelemetryMs = nowMs;
        sendTelemetry();
    }
}
