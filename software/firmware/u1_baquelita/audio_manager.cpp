#include "audio_manager.h"
#include <math.h>

#if defined(ESP_ARDUINO_VERSION_MAJOR) && (ESP_ARDUINO_VERSION_MAJOR >= 3)
#include <ESP_I2S.h>
static I2SClass g_i2sMic;
#else
#include <driver/i2s.h>
static constexpr i2s_port_t I2S_PORT = I2S_NUM_0;
#endif

AudioManager::AudioManager() : _status{false, 0, 0.0f, false} {}

bool AudioManager::begin() {
#if defined(ESP_ARDUINO_VERSION_MAJOR) && (ESP_ARDUINO_VERSION_MAJOR >= 3)
    g_i2sMic.setPins(Config::PIN_I2S_SCK, Config::PIN_I2S_WS, -1, Config::PIN_I2S_SD);
    if (!g_i2sMic.begin(I2S_MODE_STD, SAMPLE_RATE_HZ, I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_MONO)) {
        Serial.println("[ERROR] INMP441 I2S initialization failed (Arduino Core v3)");
        _status.initialized = false;
        return false;
    }
#else
    i2s_config_t cfg = {};
    cfg.mode = (i2s_mode_t)(I2S_MODE_MASTER | I2S_MODE_RX);
    cfg.sample_rate = SAMPLE_RATE_HZ;
    cfg.bits_per_sample = I2S_BITS_PER_SAMPLE_32BIT;
    cfg.channel_format = I2S_CHANNEL_FMT_ONLY_LEFT;
    cfg.communication_format = I2S_COMM_FORMAT_STAND_I2S;
    cfg.intr_alloc_flags = ESP_INTR_FLAG_LEVEL1;
    cfg.dma_buf_count = 4;
    cfg.dma_buf_len = FRAME_SAMPLES;
    cfg.use_apll = false;

    i2s_pin_config_t pins = {};
    pins.bck_io_num = Config::PIN_I2S_SCK;
    pins.ws_io_num = Config::PIN_I2S_WS;
    pins.data_out_num = I2S_PIN_NO_CHANGE;
    pins.data_in_num = Config::PIN_I2S_SD;

    if (i2s_driver_install(I2S_PORT, &cfg, 0, nullptr) != ESP_OK ||
        i2s_set_pin(I2S_PORT, &pins) != ESP_OK) {
        Serial.println("[ERROR] INMP441 I2S initialization failed");
        _status.initialized = false;
        return false;
    }
#endif
    _status.initialized = true;
    Serial.println("[OK] INMP441 I2S MEMS microphone initialized");
    return true;
}

void AudioManager::update() {
    if (!_status.initialized) {
        return;
    }

    int32_t samples[FRAME_SAMPLES];
    size_t count = 0;

#if defined(ESP_ARDUINO_VERSION_MAJOR) && (ESP_ARDUINO_VERSION_MAJOR >= 3)
    int avail = g_i2sMic.available();
    if (avail < (int)sizeof(int32_t)) {
        return;
    }
    size_t toRead = min((size_t)avail, sizeof(samples));
    size_t bytesRead = g_i2sMic.readBytes((char*)samples, toRead);
    count = bytesRead / sizeof(int32_t);
#else
    size_t bytesRead = 0;
    i2s_read(I2S_PORT, samples, sizeof(samples), &bytesRead, 0);
    count = bytesRead / sizeof(int32_t);
#endif

    if (count == 0) {
        return;
    }

    // INMP441 outputs 24-bit signed audio MSB-aligned in 32-bit words
    double sum = 0.0;
    for (size_t i = 0; i < count; ++i) {
        sum += (double)(samples[i] >> 8);
    }
    double mean = sum / (double)count;

    double sqSum = 0.0;
    for (size_t i = 0; i < count; ++i) {
        double centered = ((double)(samples[i] >> 8) - mean) / 8388608.0;
        sqSum += centered * centered;
    }

    float rms = sqrtf((float)(sqSum / (double)count));
    _status.rmsNormalized = constrain(rms * 4.0f, 0.0f, 1.0f);
    _status.levelPercent = (uint8_t)(_status.rmsNormalized * 100.0f);
    _status.soundDetected = (_status.rmsNormalized >= TRIGGER_THRESH);
}
