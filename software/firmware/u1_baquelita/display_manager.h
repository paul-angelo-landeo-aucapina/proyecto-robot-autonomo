#pragma once

#include <Arduino.h>
#include <Wire.h>
#include "robot_config.h"
#include "sensor_manager.h"
#include "audio_manager.h"
#include "navigation_controller.h"

#if !defined(TARGET_ESP32_DOIT_PIZERO)
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#endif

/**
 * @class DisplayManager
 * @brief Non-blocking manager for 128x64 SSD1306 I2C OLED display(s):
 *        - Dual OLED mode (AJV v2.0 ESP32-S3): OLED1 = Nav/ToF/Yaw, OLED2 = Mic/Battery.
 *        - Single OLED mode (AJV-PiZero v3.0 DOIT ESP32 + RPi Zero 2W): OLED1 (0x3C) compact unified HUD.
 */
class DisplayManager {
public:
    static constexpr uint8_t SCREEN_WIDTH  = 128;
    static constexpr uint8_t SCREEN_HEIGHT = 64;

    DisplayManager();

    bool begin(TwoWire& i2c0);

    void update(
        NavState state,
        const SensorReadings& sensors,
        const AudioStatus& audio,
        float panAngleDeg = 0.0f,
        bool piLinkActive = false
    );

private:
#if !defined(TARGET_ESP32_DOIT_PIZERO)
    TwoWire _wire1;
    Adafruit_SSD1306 _oled1;
    Adafruit_SSD1306 _oled2;

    bool _oled1Ready;
    bool _oled2Ready;
    uint32_t _lastRefreshMs;

    static const char* stateLabel(NavState state);
    void renderNavigationScreen(NavState state, const SensorReadings& sensors);
    void renderTelemetryScreen(const SensorReadings& sensors, const AudioStatus& audio);
    void renderUnifiedSingleScreen(
        NavState state,
        const SensorReadings& sensors,
        const AudioStatus& audio,
        float panAngleDeg,
        bool piLinkActive
    );
#endif
};
