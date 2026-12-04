#include <Arduino.h>
#include "robot_config.h"
#include "tb6612_driver.h"
#include "sensor_manager.h"
#include "audio_manager.h"
#include "display_manager.h"
#include "servo_pan_manager.h"
#include "navigation_controller.h"

TB6612Driver motors;
SensorManager sensors;
AudioManager audio;
DisplayManager displays;
ServoPanManager servoPan;
NavigationController nav(sensors, motors);

#if defined(TARGET_ESP32_DOIT_PIZERO)
HardwareSerial PiSerial(2);
#endif

uint32_t lastLoopTime = 0;
uint32_t lastTelemetryTime = 0;
uint32_t lastPiTelemetryTime = 0;

// Raspberry Pi Zero 2 W Vision Command State (CMD:<lin_pwm>,<steer_pwm>,<pan_deg>\n)
uint32_t lastPiPacketMs = 0;
int piLinearPwm = 0;
int piSteerPwm = 0;
int16_t appliedLeftPwm = 0;
int16_t appliedRightPwm = 0;
bool piTargetActive = false;
char piRxBuf[64];
uint8_t piRxIdx = 0;

void sendPiTelemetry() {
#if defined(TARGET_ESP32_DOIT_PIZERO)
    const SensorReadings& r = sensors.getReadings();
    PiSerial.printf(
        "TEL:%u,%u,%.1f,%.2f,%d\n",
        r.distFrontMm(),
        r.distRearMm(),
        r.headingDeg,
        r.vbatVolts,
        (int)nav.getState()
    );
#endif
}

void printTelemetry() {
    const SensorReadings& r = sensors.getReadings();
    const AudioStatus& a = audio.getStatus();
    const char* stateStr = "UNKNOWN";
    switch (nav.getState()) {
        case NAV_STOP:       stateStr = "STOP"; break;
        case NAV_FORWARD:    stateStr = "FORWARD"; break;
        case NAV_BACKUP:     stateStr = "BACKUP"; break;
        case NAV_PIVOT_TURN: stateStr = "PIVOT_TURN"; break;
        case NAV_EMERGENCY:  stateStr = "EMERGENCY"; break;
    }

    Serial.printf(
        "[TELEM] State: %-10s | Hdg: %6.1f deg | ToF %s: %4u/%4u mm | VBat: %.2fV (%u%%) | Mic: %3u%% | Pi: %s\n",
        stateStr,
        r.headingDeg,
        Config::TOF_FRONT_REAR_LAYOUT ? "F/R" : "L/R",
        r.distLeftMm,
        r.distRightMm,
        r.vbatVolts,
        r.vbatPercent,
        a.levelPercent,
        piTargetActive ? "TRACK" : "IDLE"
    );
}

void parsePiVisionLine(const char* line) {
    if (strcmp(line, "CMD:START") == 0) {
        nav.start();
        return;
    }
    if (strcmp(line, "CMD:STOP") == 0) {
        piTargetActive = false;
        piLinearPwm = 0;
        piSteerPwm = 0;
        appliedLeftPwm = 0;
        appliedRightPwm = 0;
        nav.stop();
        return;
    }
    if (strcmp(line, "CMD:ESTOP") == 0) {
        piTargetActive = false;
        piLinearPwm = 0;
        piSteerPwm = 0;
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
                piLinearPwm = 0;
                piSteerPwm = 0;
            } else {
                piLinearPwm = constrain(lin, -255, 255);
                piSteerPwm = constrain(steer, -255, 255);
            }
            lastPiPacketMs = millis();
            piTargetActive = true;
        }
        return;
    }

    // Legacy / direct bridge format: CMD:<linear_pwm>,<steer_pwm>[,<pan_deg>]
    if (strncmp(line, "CMD:", 4) != 0) {
        return;
    }
    int lin = 0;
    int steer = 0;
    float panDeg = 0.0f;
    if (sscanf(line + 4, "%d,%d,%f", &lin, &steer, &panDeg) >= 2) {
        piLinearPwm = constrain(lin, -255, 255);
        piSteerPwm = constrain(steer, -255, 255);
        servoPan.setTargetAngle(panDeg);
        lastPiPacketMs = millis();
        piTargetActive = true;
    }
}

void pollPiVisionBridge() {
#if defined(TARGET_ESP32_DOIT_PIZERO)
    while (PiSerial.available()) {
        char c = (char)PiSerial.read();
        if (c == '\n' || c == '\r') {
            if (piRxIdx > 0) {
                piRxBuf[piRxIdx] = '\0';
                parsePiVisionLine(piRxBuf);
                piRxIdx = 0;
            }
        } else if (piRxIdx < sizeof(piRxBuf) - 1) {
            piRxBuf[piRxIdx++] = c;
        }
    }
    if (piTargetActive && (millis() - lastPiPacketMs > Config::PI_WATCHDOG_MS)) {
        piTargetActive = false;
        piLinearPwm = 0;
        piSteerPwm = 0;
    }
#endif
}

void handleSerialCommands() {
    if (!Serial.available()) return;
    char cmd = (char)Serial.read();

    switch (cmd) {
        case 's':
        case 'S':
            Serial.println("[CMD] Starting Autonomous Mode...");
            nav.start();
            break;

        case 'x':
        case 'X':
            Serial.println("[CMD] Stopping Robot (Brake)...");
            piTargetActive = false;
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
            servoPan.setTargetAngle(0.0f);
            Serial.println("[CMD] Heading & Camera Pan reset to 0.0 deg");
            break;

        case 'h':
        case 'H':
        case '?':
            Serial.println("\n--- Available Serial Commands ---");
            Serial.println("  s : Start autonomous navigation");
            Serial.println("  x : Emergency stop / Brake");
            Serial.println("  c : Re-calibrate gyro bias");
            Serial.println("  r : Reset heading and camera pan to 0");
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
#if defined(TARGET_ESP32_DOIT_PIZERO)
    Serial.println("   2WD MINI AUTONOMOUS ROBOT - U1 FIRMWARE v4.0     ");
    Serial.println("   DOIT ESP32 (Baquelita) + ESP32-S3 TinyML Bridge  ");
#else
    Serial.println("   2WD MINI AUTONOMOUS ROBOT - FIRMWARE v3.2        ");
    Serial.println("   ESP32-S3-DevKitC + AJV 9x15cm PCB + Dual OLED    ");
#endif
    Serial.println("====================================================\n");

    Serial.println("[BOOT] Initializing TB6612FNG Motor Driver...");
    motors.begin();

    Serial.println("[BOOT] Initializing I2C0 & Sensors (MPU6050 + 2x VL53L0X)...");
    if (!sensors.begin()) {
        Serial.println("[FATAL] I2C0 sensor error. Check 3.3V power and wiring.");
    }

    if (Config::ENABLE_MIC_AUDIO) {
        Serial.println("[BOOT] Initializing INMP441 I2S Microphone...");
        audio.begin();
    } else {
        Serial.println("[BOOT] Audio microphone disabled by config.");
    }

    if (Config::ENABLE_DISPLAY) {
        Serial.println("[BOOT] Initializing SSD1306 OLED Display Subsystem...");
        displays.begin(Wire);
    } else {
        Serial.println("[BOOT] OLED display disabled by baquelita config.");
    }

    if (Config::ENABLE_SERVO_PAN) {
        servoPan.begin();
    }
    if (Config::ENABLE_PI_VISION_BRIDGE) {
#if defined(TARGET_ESP32_DOIT_PIZERO)
        PiSerial.begin(Config::PI_UART_BAUD, SERIAL_8N1, Config::PIN_PI_RX, Config::PIN_PI_TX);
        Serial.printf("[OK] ESP32-S3 UART2 Bridge active on RX=%d / TX=%d @ %lu baud\n",
                      Config::PIN_PI_RX, Config::PIN_PI_TX, (unsigned long)Config::PI_UART_BAUD);
#endif
    }

    sensors.calibrateGyro(200);
    nav.begin();

    Serial.println("\n[SYSTEM READY] Type 's' + Enter in Serial Monitor to begin.");
    lastLoopTime = millis();
}

void loop() {
    uint32_t now = millis();
    uint32_t dtMs = now - lastLoopTime;

    // 1. Optional I2S audio sampling & Pi Zero 2 W UART polling
    if (Config::ENABLE_MIC_AUDIO) {
        audio.update();
    }
    pollPiVisionBridge();

    // 2. Deterministic 50 Hz control loop (every 20 ms)
    if (dtMs >= Config::CONTROL_LOOP_MS) {
        lastLoopTime = now;
        float dtSec = (float)dtMs / 1000.0f;

        sensors.update(dtSec);
        if (Config::ENABLE_SERVO_PAN) {
            servoPan.update(dtSec);
        }

        const SensorReadings& r = sensors.getReadings();
        bool obstacleFront = Config::TOF_FRONT_REAR_LAYOUT
            ? (r.distFrontMm() < Config::TOF_OBSTACLE_DIST_MM)
            : (r.distLeftMm < Config::TOF_OBSTACLE_DIST_MM || r.distRightMm < Config::TOF_OBSTACLE_DIST_MM);
        bool criticalFront = Config::TOF_FRONT_REAR_LAYOUT
            ? (r.distFrontMm() < Config::TOF_CRITICAL_DIST_MM)
            : (r.distLeftMm < Config::TOF_CRITICAL_DIST_MM || r.distRightMm < Config::TOF_CRITICAL_DIST_MM);
        bool obstacleRear = Config::TOF_FRONT_REAR_LAYOUT &&
                            (r.distRearMm() < Config::TOF_CRITICAL_REAR_MM);
        bool blockedInBridgeDir = criticalFront ||
                                  (piLinearPwm > 0 && obstacleFront) ||
                                  (piLinearPwm < 0 && obstacleRear);

        // Hardware ToF obstacle limits always override high-level ESP32-S3 commands
        if (piTargetActive && !blockedInBridgeDir && nav.getState() == NAV_FORWARD) {
            if (piLinearPwm == 0 && piSteerPwm == 0) {
                appliedLeftPwm = 0;
                appliedRightPwm = 0;
                motors.brake();
            } else {
                int16_t leftPwm  = (int16_t)constrain(piLinearPwm - piSteerPwm, -255, 255);
                int16_t rightPwm = (int16_t)constrain(piLinearPwm + piSteerPwm, -255, 255);
                appliedLeftPwm = leftPwm;
                appliedRightPwm = rightPwm;
                motors.setMotors(leftPwm, rightPwm);
            }
        } else {
            appliedLeftPwm = 0;
            appliedRightPwm = 0;
            nav.update(dtSec);
        }

        if (now - lastPiTelemetryTime >= Config::BRIDGE_TELEMETRY_MS) {
            lastPiTelemetryTime = now;
            sendPiTelemetry();
        }

        if (now - lastTelemetryTime >= Config::TELEMETRY_MS) {
            lastTelemetryTime = now;
            printTelemetry();
        }
    }

    // 3. Throttled 8 Hz OLED refresh (isolated on I2C1)
    displays.update(
        nav.getState(),
        sensors.getReadings(),
        audio.getStatus(),
        servoPan.getCurrentAngle(),
        piTargetActive
    );

    handleSerialCommands();
}
