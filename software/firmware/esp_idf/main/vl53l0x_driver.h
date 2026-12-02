#pragma once

#include <stdint.h>
#include <stdbool.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/i2c.h"
#include "driver/gpio.h"
#include "esp_timer.h"

#define VL53L0X_DEFAULT_ADDR              0x29
#define VL53L0X_REG_SYSRANGE_START        0x00
#define VL53L0X_REG_SYSTEM_SEQUENCE_CFG   0x01
#define VL53L0X_REG_INTERRUPT_CFG_GPIO    0x0A
#define VL53L0X_REG_INTERRUPT_CLEAR       0x0B
#define VL53L0X_REG_RESULT_INT_STATUS     0x13
#define VL53L0X_REG_RESULT_RANGE_MM       0x1E
#define VL53L0X_REG_GPIO_HV_MUX_ACTIVE    0x84
#define VL53L0X_REG_VHV_PAD_EXTSUP        0x89
#define VL53L0X_REG_I2C_SLAVE_ADDR        0x8A

typedef struct {
    i2c_port_t i2c_port;
    uint8_t addr;
    gpio_num_t xshut_pin;
    uint8_t stop_variable;
    bool ready;
    uint16_t last_dist_mm;
} vl53l0x_dev_t;

static inline esp_err_t vl53_w8(i2c_port_t port, uint8_t addr, uint8_t reg, uint8_t val) {
    uint8_t buf[2] = {reg, val};
    return i2c_master_write_to_device(port, addr, buf, sizeof(buf), pdMS_TO_TICKS(30));
}

static inline esp_err_t vl53_r8(i2c_port_t port, uint8_t addr, uint8_t reg, uint8_t *out) {
    return i2c_master_write_read_device(port, addr, &reg, 1, out, 1, pdMS_TO_TICKS(30));
}

static inline esp_err_t vl53_r16(i2c_port_t port, uint8_t addr, uint8_t reg, uint16_t *out) {
    uint8_t buf[2] = {0};
    esp_err_t err = i2c_master_write_read_device(port, addr, &reg, 1, buf, 2, pdMS_TO_TICKS(30));
    if (err == ESP_OK) {
        *out = (uint16_t)((buf[0] << 8) | buf[1]);
    }
    return err;
}

static bool vl53_single_ref_cal(vl53l0x_dev_t *dev, uint8_t vhv_init_byte) {
    vl53_w8(dev->i2c_port, dev->addr, VL53L0X_REG_SYSRANGE_START, 0x01 | vhv_init_byte);
    int64_t t0 = esp_timer_get_time();
    uint8_t status = 0;
    while (1) {
        if (vl53_r8(dev->i2c_port, dev->addr, VL53L0X_REG_RESULT_INT_STATUS, &status) != ESP_OK) return false;
        if ((status & 0x07) != 0) break;
        if ((esp_timer_get_time() - t0) > 250000) return false;
        vTaskDelay(pdMS_TO_TICKS(2));
    }
    vl53_w8(dev->i2c_port, dev->addr, VL53L0X_REG_INTERRUPT_CLEAR, 0x01);
    vl53_w8(dev->i2c_port, dev->addr, VL53L0X_REG_SYSRANGE_START, 0x00);
    return true;
}

static bool vl53l0x_init_continuous(vl53l0x_dev_t *dev, i2c_port_t port, gpio_num_t xshut, uint8_t target_addr) {
    static const uint8_t tuning[][2] = {
        {0xFF, 0x01}, {0x00, 0x00}, {0xFF, 0x00}, {0x09, 0x00}, {0x10, 0x00},
        {0x11, 0x00}, {0x24, 0x01}, {0x25, 0xFF}, {0x75, 0x00}, {0xFF, 0x01},
        {0x4E, 0x2C}, {0x48, 0x00}, {0x30, 0x20}, {0xFF, 0x00}, {0x30, 0x09},
        {0x54, 0x00}, {0x31, 0x04}, {0x32, 0x03}, {0x40, 0x83}, {0x46, 0x25},
        {0x60, 0x00}, {0x27, 0x00}, {0x50, 0x06}, {0x51, 0x00}, {0x52, 0x96},
        {0x56, 0x08}, {0x57, 0x30}, {0x61, 0x00}, {0x62, 0x00}, {0x64, 0x00},
        {0x65, 0x00}, {0x66, 0xA0}, {0xFF, 0x01}, {0x22, 0x32}, {0x47, 0x14},
        {0x49, 0xFF}, {0x4A, 0x00}, {0xFF, 0x00}, {0x7A, 0x0A}, {0x7B, 0x00},
        {0x78, 0x21}, {0xFF, 0x01}, {0x23, 0x34}, {0x42, 0x00}, {0x44, 0xFF},
        {0x45, 0x26}, {0x46, 0x05}, {0x40, 0x40}, {0x0E, 0x06}, {0x20, 0x1A},
        {0x43, 0x40}, {0xFF, 0x00}, {0x34, 0x03}, {0x35, 0x44}, {0xFF, 0x01},
        {0x31, 0x04}, {0x4B, 0x09}, {0x4C, 0x05}, {0x4D, 0x04}, {0xFF, 0x00},
        {0x44, 0x00}, {0x45, 0x20}, {0x47, 0x08}, {0x48, 0x28}, {0x67, 0x00},
        {0x70, 0x04}, {0x71, 0x01}, {0x72, 0xFE}, {0x76, 0x00}, {0x77, 0x00},
        {0xFF, 0x01}, {0x0D, 0x01}, {0xFF, 0x00}, {0x80, 0x01}, {0x01, 0xF8},
        {0xFF, 0x01}, {0x8E, 0x01}, {0x00, 0x01}, {0xFF, 0x00}, {0x80, 0x00}
    };

    dev->i2c_port = port;
    dev->xshut_pin = xshut;
    dev->addr = VL53L0X_DEFAULT_ADDR;
    dev->ready = false;
    dev->last_dist_mm = 2000;

    gpio_set_level(xshut, 1);
    vTaskDelay(pdMS_TO_TICKS(15));

    if (target_addr != VL53L0X_DEFAULT_ADDR) {
        if (vl53_w8(port, VL53L0X_DEFAULT_ADDR, VL53L0X_REG_I2C_SLAVE_ADDR, target_addr & 0x7F) != ESP_OK) {
            return false;
        }
        dev->addr = target_addr;
        vTaskDelay(pdMS_TO_TICKS(5));
    }

    uint8_t val = 0;
    if (vl53_r8(port, dev->addr, VL53L0X_REG_VHV_PAD_EXTSUP, &val) != ESP_OK) return false;
    vl53_w8(port, dev->addr, VL53L0X_REG_VHV_PAD_EXTSUP, val | 0x01);
    vl53_w8(port, dev->addr, 0x88, 0x00);
    vl53_w8(port, dev->addr, 0x80, 0x01);
    vl53_w8(port, dev->addr, 0xFF, 0x01);
    vl53_w8(port, dev->addr, 0x00, 0x00);
    vl53_r8(port, dev->addr, 0x91, &dev->stop_variable);
    vl53_w8(port, dev->addr, 0x00, 0x01);
    vl53_w8(port, dev->addr, 0xFF, 0x00);
    vl53_w8(port, dev->addr, 0x80, 0x00);

    for (size_t i = 0; i < sizeof(tuning) / sizeof(tuning[0]); i++) {
        vl53_w8(port, dev->addr, tuning[i][0], tuning[i][1]);
    }

    vl53_w8(port, dev->addr, VL53L0X_REG_INTERRUPT_CFG_GPIO, 0x04);
    if (vl53_r8(port, dev->addr, VL53L0X_REG_GPIO_HV_MUX_ACTIVE, &val) == ESP_OK) {
        vl53_w8(port, dev->addr, VL53L0X_REG_GPIO_HV_MUX_ACTIVE, val & (uint8_t)~0x10);
    }
    vl53_w8(port, dev->addr, VL53L0X_REG_INTERRUPT_CLEAR, 0x01);

    vl53_w8(port, dev->addr, VL53L0X_REG_SYSTEM_SEQUENCE_CFG, 0x01);
    vl53_single_ref_cal(dev, 0x40);
    vl53_w8(port, dev->addr, VL53L0X_REG_SYSTEM_SEQUENCE_CFG, 0x02);
    vl53_single_ref_cal(dev, 0x00);
    vl53_w8(port, dev->addr, VL53L0X_REG_SYSTEM_SEQUENCE_CFG, 0xE8);

    // Iniciar medicion continua back-to-back
    vl53_w8(port, dev->addr, 0x80, 0x01);
    vl53_w8(port, dev->addr, 0xFF, 0x01);
    vl53_w8(port, dev->addr, 0x00, 0x00);
    vl53_w8(port, dev->addr, 0x91, dev->stop_variable);
    vl53_w8(port, dev->addr, 0x00, 0x01);
    vl53_w8(port, dev->addr, 0xFF, 0x00);
    vl53_w8(port, dev->addr, 0x80, 0x00);
    vl53_w8(port, dev->addr, VL53L0X_REG_SYSRANGE_START, 0x02);

    dev->ready = true;
    return true;
}

static uint16_t vl53l0x_read_nonblocking(vl53l0x_dev_t *dev) {
    if (!dev->ready) return 2000;
    uint8_t status = 0;
    if (vl53_r8(dev->i2c_port, dev->addr, VL53L0X_REG_RESULT_INT_STATUS, &status) == ESP_OK) {
        if ((status & 0x07) != 0) {
            uint16_t d = 2000;
            if (vl53_r16(dev->i2c_port, dev->addr, VL53L0X_REG_RESULT_RANGE_MM, &d) == ESP_OK) {
                dev->last_dist_mm = (d >= 20 && d < 8190) ? d : 2000;
            }
            vl53_w8(dev->i2c_port, dev->addr, VL53L0X_REG_INTERRUPT_CLEAR, 0x01);
        }
    }
    return dev->last_dist_mm;
}
