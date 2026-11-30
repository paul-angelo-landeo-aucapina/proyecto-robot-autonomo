#include <Arduino.h>
#include "robot_config.h"
#include "tb6612_driver.h"
#include "sensor_manager.h"
#include "audio_manager.h"
#include "display_manager.h"
#include "navigation_controller.h"

TB6612Driver motors;
SensorManager sensors;
AudioManager audio;
DisplayManager displays;
NavigationController nav(sensors, motors);

uint32_t lastLoopTime = 0;
uint32_t lastTelemetryTime = 0;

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
        "[TELEM] State: %-10s | Hdg: %6.1f deg | Yaw: %5.1f dps | ToF-L: %4u mm | ToF-R: %4u mm | VBat: %.2fV (%u%%) | Mic: %3u%%\n",
        stateStr, r.headingDeg, r.yawRateDps, r.distLeftMm, r.distRightMm, r.vbatVolts, r.vbatPercent, a.levelPercent
    );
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
            Serial.println("  r : Reset current heading to 0");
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
    Serial.println("   2WD MINI AUTONOMOUS ROBOT - FIRMWARE v3.0        ");
    Serial.println("   ESP32-S3-DevKitC + AJV 9x15cm PCB + Dual OLED    ");
    Serial.println("====================================================\n");

    Serial.println("[BOOT] Initializing TB6612FNG Motor Driver...");
    motors.begin();

    Serial.println("[BOOT] Initializing I2C0 & Sensors (MPU6050 + 2x VL53L0X)...");
    if (!sensors.begin()) {
        Serial.println("[FATAL] I2C0 sensor error. Check 3.3V power and wiring.");
    }

    Serial.println("[BOOT] Initializing INMP441 I2S Microphone...");
    audio.begin();

    Serial.println("[BOOT] Initializing Dual SSD1306 OLED Displays...");
    displays.begin(Wire);

    sensors.calibrateGyro(200);
    nav.begin();

    Serial.println("\n[SYSTEM READY] Type 's' + Enter in Serial Monitor to begin.");
    lastLoopTime = millis();
}

void loop() {
    uint32_t now = millis();
    uint32_t dtMs = now - lastLoopTime;

    // 1. Non-blocking I2S audio sampling
    audio.update();

    // 2. Deterministic 50 Hz control loop (every 20 ms)
    if (dtMs >= Config::CONTROL_LOOP_MS) {
        lastLoopTime = now;
        float dtSec = (float)dtMs / 1000.0f;

        sensors.update(dtSec);
        nav.update(dtSec);

        if (now - lastTelemetryTime >= Config::TELEMETRY_MS) {
            lastTelemetryTime = now;
            printTelemetry();
        }
    }

    // 3. Throttled 8 Hz dual OLED refresh (isolated on I2C1)
    displays.update(nav.getState(), sensors.getReadings(), audio.getStatus());

    handleSerialCommands();
}
