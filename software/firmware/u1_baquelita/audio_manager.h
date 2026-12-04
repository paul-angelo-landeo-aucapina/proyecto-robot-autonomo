#pragma once

#include <Arduino.h>
#include "robot_config.h"

/**
 * @struct AudioStatus
 * @brief Real-time acoustic metrics sampled from the INMP441 I2S MEMS microphone.
 */
struct AudioStatus {
    bool initialized;
    uint8_t levelPercent; // Normalized RMS energy (0 - 100%)
    float rmsNormalized;  // Linear normalized RMS amplitude (0.0 - 1.0)
    bool soundDetected;   // True when RMS exceeds acoustic activity threshold
};

/**
 * @class AudioManager
 * @brief Non-blocking INMP441 I2S microphone driver on ESP32-S3.
 */
class AudioManager {
public:
    AudioManager();

    /**
     * @brief Configure ESP32-S3 I2S RX peripheral for INMP441 (16 kHz mono).
     * @return true if I2S driver started cleanly.
     */
    bool begin();

    /**
     * @brief Drain available I2S samples without blocking the 50 Hz control loop.
     */
    void update();

    const AudioStatus& getStatus() const { return _status; }

private:
    AudioStatus _status;
    static constexpr uint32_t SAMPLE_RATE_HZ = 16000;
    static constexpr size_t FRAME_SAMPLES    = 128;
    static constexpr float TRIGGER_THRESH    = 0.08f;
};
