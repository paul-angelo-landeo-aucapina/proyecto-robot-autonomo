#include <Arduino.h>
#include "robot_config.h"
#include "tb6612_driver.h"
#include "sensor_manager.h"
#include "navigation_controller.h"

TB6612Driver motors;
SensorManager sensors;
NavigationController nav(sensors, motors);
HardwareSerial S3Serial(2);

uint32_t lastLoopTime = 0;
uint32_t lastTelemetryTime = 0;
uint32_t lastS3TelemetryTime = 0;

// Off-board ESP32-S3 TinyML Coprocessor Bridge State (UART2 via J_BUS:8,10)
uint32_t lastS3PacketMs = 0;
int s3LinearPwm = 0;
int s3SteerPwm = 0;
int16_t appliedLeftPwm = 0;
int16_t appliedRightPwm = 0;
bool s3LinkActive = false;
char s3RxBuf[64];
uint8_t s3RxIdx = 0;

void sendS3Telemetry() {
    const SensorReadings& r = sensors.getReadings();
    S3Serial.printf(
        "TEL:%u,%u,%.1f,%.2f,%d\n",
        r.distFrontMm(),
        r.distRearMm(),
        r.headingDeg,
        r.vbatVolts,
        static_cast<int>(nav.getState())
    );
}

void printTelemetry() {
    const SensorReadings& r = sensors.getReadings();
    const char* stateStr = "UNKNOWN";
    switch (nav.getState()) {
        case NAV_STOP:       stateStr = "STOP"; break;
        case NAV_FORWARD:    stateStr = "FORWARD"; break;
        case NAV_BACKUP:     stateStr = "BACKUP"; break;
        case NAV_PIVOT_TURN: stateStr = "PIVOT_TURN"; break;
        case NAV_EMERGENCY:  stateStr = "EMERGENCY"; break;
    }

    char frontBuf[8];
    char rearBuf[8];
    if (r.frontValid()) {
        snprintf(frontBuf, sizeof(frontBuf), "%4u", r.distFrontMm());
    } else {
        snprintf(frontBuf, sizeof(frontBuf), " ERR");
    }
    if (r.rearValid()) {
        snprintf(rearBuf, sizeof(rearBuf), "%4u", r.distRearMm());
    } else {
        snprintf(rearBuf, sizeof(rearBuf), " ERR");
    }

    Serial.printf(
        "[TELEM] State: %-10s | Hdg: %6.1f deg | ToF F/R: %s/%s mm | VBat: %.2fV (%u%%) | S3: %s\n",
        stateStr,
        r.headingDeg,
        frontBuf,
        rearBuf,
        r.vbatVolts,
        r.vbatPercent,
        s3LinkActive ? "TINYML" : "IDLE"
    );
}

void parseS3Line(const char* line) {
    if (strcmp(line, "CMD:START") == 0) {
        nav.start();
        return;
    }
    if (strcmp(line, "CMD:STOP") == 0) {
        s3LinkActive = false;
        s3LinearPwm = 0;
        s3SteerPwm = 0;
        appliedLeftPwm = 0;
        appliedRightPwm = 0;
        nav.stop();
        return;
    }
    if (strcmp(line, "CMD:ESTOP") == 0) {
        s3LinkActive = false;
        s3LinearPwm = 0;
        s3SteerPwm = 0;
        appliedLeftPwm = 0;
        appliedRightPwm = 0;
        nav.stop();
        motors.brake();
        return;
    }
    if (strcmp(line, "CMD:RESET_HDG") == 0) {
        sensors.resetHeading();
        return;
    }

    // TinyML coprocessor format: $TINYML,<linear_pwm>,<steer_pwm>,<action_id>
    if (strncmp(line, "$TINYML,", 8) == 0) {
        int lin = 0;
        int steer = 0;
        int act = 0;
        if (sscanf(line + 8, "%d,%d,%d", &lin, &steer, &act) >= 2) {
            if (act == 3) { // TINYML_EMERGENCY_STOP
                s3LinearPwm = 0;
                s3SteerPwm = 0;
            } else {
                s3LinearPwm = constrain(lin, -255, 255);
                s3SteerPwm = constrain(steer, -255, 255);
            }
            lastS3PacketMs = millis();
            s3LinkActive = true;
        }
        return;
    }

    // Direct motion bridge format: CMD:<linear_pwm>,<steer_pwm>
    if (strncmp(line, "CMD:", 4) == 0) {
        int lin = 0;
        int steer = 0;
        if (sscanf(line + 4, "%d,%d", &lin, &steer) >= 2) {
            s3LinearPwm = constrain(lin, -255, 255);
            s3SteerPwm = constrain(steer, -255, 255);
            lastS3PacketMs = millis();
            s3LinkActive = true;
        }
    }
}

void pollS3Bridge() {
    while (S3Serial.available()) {
        char c = static_cast<char>(S3Serial.read());
        if (c == '\n' || c == '\r') {
            if (s3RxIdx > 0) {
                s3RxBuf[s3RxIdx] = '\0';
                parseS3Line(s3RxBuf);
                s3RxIdx = 0;
            }
        } else if (s3RxIdx < sizeof(s3RxBuf) - 1) {
            s3RxBuf[s3RxIdx++] = c;
        }
    }
    if (s3LinkActive && (millis() - lastS3PacketMs > Config::S3_WATCHDOG_MS)) {
        s3LinkActive = false;
        s3LinearPwm = 0;
        s3SteerPwm = 0;
    }
}

void handleSerialCommands() {
    if (!Serial.available()) return;
    char cmd = static_cast<char>(Serial.read());

    switch (cmd) {
        case 's':
        case 'S':
            Serial.println("[CMD] Starting Autonomous Mode...");
            nav.start();
            break;

        case 'x':
        case 'X':
            Serial.println("[CMD] Stopping Robot (Brake)...");
            s3LinkActive = false;
            nav.stop();
            break;

        case 'c':
        case 'C':
            nav.stop();
            sensors.calibrateGyro(200);
            break;

        case 'r':
        case 'R':
            sensors.resetHeading();
            Serial.println("[CMD] Heading reset to 0.0 deg");
            break;

        case 'h':
        case 'H':
        case '?':
            Serial.println("\n--- Available Serial Commands ---");
            Serial.println("  s : Start autonomous navigation");
            Serial.println("  x : Emergency stop / Brake");
            Serial.println("  c : Re-calibrate gyro bias");
            Serial.println("  r : Reset heading to 0.0 deg");
            Serial.println("---------------------------------\n");
            break;

        default:
            break;
    }
}

void setup() {
    Serial.begin(115200);
    delay(1000);

    Serial.println("\n====================================================");
    Serial.println("   2WD MINI AUTONOMOUS ROBOT - U1 BAQUELITA v4.1    ");
    Serial.println("   DOIT ESP32 + TB6612 + MPU6050 + 2xVL53L0X + S3   ");
    Serial.println("====================================================\n");

    Serial.println("[BOOT] Initializing TB6612FNG Motor Driver...");
    motors.begin();

    Serial.println("[BOOT] Initializing I2C0 & Sensors (MPU6050 + Front/Rear VL53L0X)...");
    if (!sensors.begin()) {
        Serial.println("[WARN] One or more I2C0 sensors did not respond. Check wiring / power.");
    }

    S3Serial.begin(Config::S3_UART_BAUD, SERIAL_8N1, Config::PIN_S3_RX, Config::PIN_S3_TX);
    Serial.printf(
        "[OK] ESP32-S3 UART2 Bridge active on RX2=GPIO%d / TX2=GPIO%d @ %lu baud\n",
        Config::PIN_S3_RX,
        Config::PIN_S3_TX,
        static_cast<unsigned long>(Config::S3_UART_BAUD)
    );

    sensors.calibrateGyro(200);
    nav.begin();

    Serial.println("\n[SYSTEM READY] Type 's' + Enter in Serial Monitor to test locally.");
    lastLoopTime = millis();
}

void loop() {
    uint32_t now = millis();
    uint32_t dtMs = now - lastLoopTime;

    pollS3Bridge();

    // Deterministic 50 Hz control loop (every 20 ms)
    if (dtMs >= Config::CONTROL_LOOP_MS) {
        lastLoopTime = now;
        float dtSec = static_cast<float>(dtMs) / 1000.0f;

        sensors.update(dtSec);

        const SensorReadings& r = sensors.getReadings();
        bool obstacleFront = r.distFrontMm() < Config::TOF_OBSTACLE_DIST_MM;
        bool criticalFront = r.distFrontMm() < Config::TOF_CRITICAL_DIST_MM;
        bool obstacleRear = r.distRearMm() < Config::TOF_CRITICAL_REAR_MM;
        bool blockedInBridgeDir = criticalFront ||
                                  (s3LinearPwm > 0 && obstacleFront) ||
                                  (s3LinearPwm < 0 && obstacleRear);

        // Local ToF hardware limits always override high-level ESP32-S3 commands
        if (s3LinkActive && !blockedInBridgeDir && nav.getState() == NAV_FORWARD) {
            if (s3LinearPwm == 0 && s3SteerPwm == 0) {
                appliedLeftPwm = 0;
                appliedRightPwm = 0;
                motors.brake();
            } else {
                int16_t leftPwm  = static_cast<int16_t>(constrain(s3LinearPwm - s3SteerPwm, -255, 255));
                int16_t rightPwm = static_cast<int16_t>(constrain(s3LinearPwm + s3SteerPwm, -255, 255));
                appliedLeftPwm = leftPwm;
                appliedRightPwm = rightPwm;
                motors.setMotors(leftPwm, rightPwm);
            }
        } else {
            appliedLeftPwm = 0;
            appliedRightPwm = 0;
            nav.update(dtSec);
        }

        if (now - lastS3TelemetryTime >= Config::S3_TELEMETRY_MS) {
            lastS3TelemetryTime = now;
            sendS3Telemetry();
        }

        if (now - lastTelemetryTime >= Config::TELEMETRY_MS) {
            lastTelemetryTime = now;
            printTelemetry();
        }
    }

    handleSerialCommands();
}
