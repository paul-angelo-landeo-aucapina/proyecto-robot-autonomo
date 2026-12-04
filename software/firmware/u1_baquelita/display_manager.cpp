#include "display_manager.h"

#if defined(TARGET_ESP32_DOIT_PIZERO)

DisplayManager::DisplayManager() {}

bool DisplayManager::begin(TwoWire&) {
    return false;
}

void DisplayManager::update(
    NavState,
    const SensorReadings&,
    const AudioStatus&,
    float,
    bool
) {}

#else

DisplayManager::DisplayManager()
    : _wire1(1),
      _oled1(SCREEN_WIDTH, SCREEN_HEIGHT, &_wire1, -1),
      _oled2(SCREEN_WIDTH, SCREEN_HEIGHT, &_wire1, -1),
      _oled1Ready(false),
      _oled2Ready(false),
      _lastRefreshMs(0) {}

bool DisplayManager::begin(TwoWire& i2c0) {
    if (!Config::ENABLE_DISPLAY) {
        _oled1Ready = false;
        _oled2Ready = false;
        return false;
    }

    _wire1.begin(Config::PIN_I2C1_SDA, Config::PIN_I2C1_SCL, Config::I2C_FREQ);
    delay(20);

    _oled1Ready = _oled1.begin(SSD1306_SWITCHCAPVCC, Config::ADDR_OLED_1, false, false);
    if (_oled1Ready) {
        _oled1.clearDisplay();
        _oled1.setTextColor(SSD1306_WHITE);
        _oled1.setTextSize(1);
        _oled1.setCursor(0, 0);
        _oled1.println(Config::ENABLE_DUAL_OLED ? "AJV 2WD ROBOT v2.0" : "AJV-PiZero v3.0");
        _oled1.println(Config::ENABLE_DUAL_OLED ? "OLED1: NAV/TOF" : "OLED1: UNIFIED HUD");
        _oled1.display();
        Serial.printf("[OK] OLED 1 SSD1306 initialized at 0x%02X (I2C1)\n", Config::ADDR_OLED_1);
    } else {
        Serial.printf("[WARN] OLED 1 not found at 0x%02X (I2C1)\n", Config::ADDR_OLED_1);
    }

    if (!Config::ENABLE_DUAL_OLED) {
        _oled2Ready = false;
        return _oled1Ready;
    }

    if (Config::OLED_2_ON_I2C0) {
        _oled2 = Adafruit_SSD1306(SCREEN_WIDTH, SCREEN_HEIGHT, &i2c0, -1);
        _oled2Ready = _oled2.begin(SSD1306_SWITCHCAPVCC, Config::ADDR_OLED_1, false, false);
    } else {
        _oled2Ready = _oled2.begin(SSD1306_SWITCHCAPVCC, Config::ADDR_OLED_2, false, false);
    }

    if (_oled2Ready) {
        _oled2.clearDisplay();
        _oled2.setTextColor(SSD1306_WHITE);
        _oled2.setTextSize(1);
        _oled2.setCursor(0, 0);
        _oled2.println("AJV 2WD ROBOT");
        _oled2.println("OLED2: MIC/BAT");
        _oled2.display();
        Serial.printf("[OK] OLED 2 SSD1306 initialized (%s)\n",
                      Config::OLED_2_ON_I2C0 ? "I2C0 0x3C" : "I2C1 0x3D");
    } else {
        Serial.println("[WARN] OLED 2 not detected");
    }

    return _oled1Ready || _oled2Ready;
}

void DisplayManager::update(
    NavState state,
    const SensorReadings& sensors,
    const AudioStatus& audio,
    float panAngleDeg,
    bool piLinkActive
) {
    if (!Config::ENABLE_DISPLAY) {
        return;
    }

    uint32_t now = millis();
    if (now - _lastRefreshMs < Config::DISPLAY_LOOP_MS) {
        return;
    }
    _lastRefreshMs = now;

    if (!Config::ENABLE_DUAL_OLED) {
        if (_oled1Ready) {
            renderUnifiedSingleScreen(state, sensors, audio, panAngleDeg, piLinkActive);
        }
        return;
    }

    if (_oled1Ready) {
        renderNavigationScreen(state, sensors);
    }
    if (_oled2Ready) {
        renderTelemetryScreen(sensors, audio);
    }
}

const char* DisplayManager::stateLabel(NavState state) {
    switch (state) {
        case NAV_STOP:       return "STOP";
        case NAV_FORWARD:    return "FORWARD";
        case NAV_BACKUP:     return "BACKUP";
        case NAV_PIVOT_TURN: return "PIVOT";
        case NAV_EMERGENCY:  return "EMERG";
        default:             return "UNKNOWN";
    }
}

void DisplayManager::renderNavigationScreen(NavState state, const SensorReadings& sensors) {
    _oled1.clearDisplay();
    _oled1.setTextSize(1);
    _oled1.setCursor(0, 0);
    _oled1.printf("STATE: %s\n", stateLabel(state));
    _oled1.drawFastHLine(0, 10, SCREEN_WIDTH, SSD1306_WHITE);

    _oled1.setCursor(0, 15);
    _oled1.printf("ToF-L: %4u mm\n", sensors.distLeftMm);
    uint8_t barL = (uint8_t)constrain(map((long)sensors.distLeftMm, 0, 600, 0, 120), 0, 120);
    _oled1.drawRect(0, 25, 124, 6, SSD1306_WHITE);
    _oled1.fillRect(2, 27, barL, 2, SSD1306_WHITE);

    _oled1.setCursor(0, 35);
    _oled1.printf("ToF-R: %4u mm\n", sensors.distRightMm);
    uint8_t barR = (uint8_t)constrain(map((long)sensors.distRightMm, 0, 600, 0, 120), 0, 120);
    _oled1.drawRect(0, 45, 124, 6, SSD1306_WHITE);
    _oled1.fillRect(2, 47, barR, 2, SSD1306_WHITE);

    _oled1.setCursor(0, 55);
    _oled1.printf("HDG:%6.1f  YAW:%5.1f", sensors.headingDeg, sensors.yawRateDps);
    _oled1.display();
}

void DisplayManager::renderTelemetryScreen(const SensorReadings& sensors, const AudioStatus& audio) {
    _oled2.clearDisplay();
    _oled2.setTextSize(1);
    _oled2.setCursor(0, 0);
    _oled2.printf("BATT: %.2fV (%3u%%)\n", sensors.vbatVolts, sensors.vbatPercent);

    uint8_t batW = (uint8_t)constrain(map((long)sensors.vbatPercent, 0, 100, 0, 118), 0, 118);
    _oled2.drawRect(0, 12, 122, 8, SSD1306_WHITE);
    _oled2.drawRect(122, 14, 3, 4, SSD1306_WHITE);
    _oled2.fillRect(2, 14, batW, 4, SSD1306_WHITE);

    _oled2.setCursor(0, 26);
    _oled2.printf("MIC INMP441: %s\n", audio.initialized ? "READY" : "OFF");
    _oled2.setCursor(0, 37);
    _oled2.printf("LVL: %3u%%  PEAK: %s\n", audio.levelPercent, audio.soundDetected ? "YES" : "NO");

    uint8_t micW = (uint8_t)constrain(map((long)audio.levelPercent, 0, 100, 0, 120), 0, 120);
    _oled2.drawRect(0, 49, 124, 8, SSD1306_WHITE);
    _oled2.fillRect(2, 51, micW, 4, SSD1306_WHITE);
    _oled2.display();
}

void DisplayManager::renderUnifiedSingleScreen(
    NavState state,
    const SensorReadings& sensors,
    const AudioStatus& audio,
    float panAngleDeg,
    bool piLinkActive
) {
    _oled1.clearDisplay();
    _oled1.setTextSize(1);
    _oled1.setCursor(0, 0);
    _oled1.printf("ST:%-7s PI:%s\n", stateLabel(state), piLinkActive ? "VISION" : "LOCAL");
    _oled1.drawFastHLine(0, 10, SCREEN_WIDTH, SSD1306_WHITE);

    _oled1.setCursor(0, 14);
    if (Config::TOF_FRONT_REAR_LAYOUT) {
        _oled1.printf("FRT:%4umm RER:%4umm\n", sensors.distFrontMm(), sensors.distRearMm());
    } else {
        _oled1.printf("L:%4umm  R:%4umm\n", sensors.distLeftMm, sensors.distRightMm);
    }

    _oled1.setCursor(0, 26);
    if (Config::ENABLE_SERVO_PAN) {
        _oled1.printf("HDG:%5.1f PAN:%+4.0fd\n", sensors.headingDeg, panAngleDeg);
    } else {
        _oled1.printf("HDG:%5.1f YAW:%+5.1f\n", sensors.headingDeg, sensors.yawRateDps);
    }

    _oled1.setCursor(0, 38);
    _oled1.printf("BAT:%.2fV(%3u%%)\n", sensors.vbatVolts, sensors.vbatPercent);

    _oled1.setCursor(0, 50);
    _oled1.printf("MIC:%3u%% %s", audio.levelPercent, audio.soundDetected ? "[PEAK]" : "");
    _oled1.display();
}

#endif
