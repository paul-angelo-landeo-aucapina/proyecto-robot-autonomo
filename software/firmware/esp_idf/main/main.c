/**
 * =========================================================================================
 * PROYECTO: Robot Movil Autonomo con Estabilizacion Inercial, ToF y Vision YOLO
 * ENTORNO: ESP-IDF (C Nativo + FreeRTOS Dual-Core) para ESP32 / ESP32-S3
 *
 * Arquitectura Dual-Core FreeRTOS:
 *   - Core 0: Lectura de sensores (MPU6050 @ 100Hz + 2x VL53L0X ToF), receptor UART YOLO
 *             ($YOLO,lin,steer,det o CMD:lin,steer) y Telemetria $TELEM @ 50Hz.
 *   - Core 1: Control en Tiempo Real (FSM + Subsumption ToF + PI Heading Hold + PWM 20kHz).
 * =========================================================================================
 */

#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include <math.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/semphr.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "esp_log.h"
#include "driver/gpio.h"
#include "driver/ledc.h"
#include "driver/i2c.h"
#include "driver/uart.h"
#include "vl53l0x_driver.h"

static const char *TAG = "ROBOT_CORE";

// =========================================================================================
// 1. ASIGNACION DE PINES (COMPATIBLE ESP32 Y ESP32-S3)
// =========================================================================================
#if defined(CONFIG_IDF_TARGET_ESP32S3)
    #define I2C_MASTER_SDA_IO   8
    #define I2C_MASTER_SCL_IO   9
    #define PIN_XSHUT_LEFT      10
    #define PIN_XSHUT_RIGHT     11
    #define PIN_TB6612_STBY     47
    #define PIN_MOTOR_L_IN1     17
    #define PIN_MOTOR_L_IN2     18
    #define PIN_MOTOR_L_PWM     16
    #define PIN_MOTOR_R_IN1     41
    #define PIN_MOTOR_R_IN2     40
    #define PIN_MOTOR_R_PWM     42
    #define VL53L0X_ADDR_LEFT   0x30
    #define VL53L0X_ADDR_RIGHT  0x29
#else
    #define I2C_MASTER_SDA_IO   21
    #define I2C_MASTER_SCL_IO   22
    #define PIN_XSHUT_LEFT      18
    #define PIN_XSHUT_RIGHT     19
    #define PIN_TB6612_STBY     4
    #define PIN_MOTOR_L_IN1     25
    #define PIN_MOTOR_L_IN2     26
    #define PIN_MOTOR_L_PWM     27
    #define PIN_MOTOR_R_IN1     14
    #define PIN_MOTOR_R_IN2     12
    #define PIN_MOTOR_R_PWM     13
    #define VL53L0X_ADDR_LEFT   0x30
    #define VL53L0X_ADDR_RIGHT  0x31
#endif

#define I2C_MASTER_NUM              I2C_NUM_0
#define I2C_MASTER_FREQ_HZ          400000
#define MPU6050_ADDR                0x68

// =========================================================================================
// 2. CONFIGURACION PWM (LEDC A 20 kHz) Y PARAMETROS
// =========================================================================================
#define LEDC_TIMER_SPEED_MODE       LEDC_LOW_SPEED_MODE
#define LEDC_PWM_TIMER              LEDC_TIMER_0
#define LEDC_PWM_FREQ               20000
#define LEDC_PWM_RES                LEDC_TIMER_8_BIT
#define LEDC_CH_LEFT                LEDC_CHANNEL_0
#define LEDC_CH_RIGHT               LEDC_CHANNEL_1

#define BASE_PWM                    160
#define MIN_PWM                     110
#define MAX_PWM                     255

#define DIST_CRITICAL_MM            80
#define DIST_BRAKE_MM               180
#define TURN_TOLERANCE_DEG          3.0f
#define YOLO_WATCHDOG_US            800000LL

// =========================================================================================
// 3. ESTRUCTURAS Y VARIABLES GLOBALES COMPARTIDAS
// =========================================================================================
typedef enum {
    STATE_CALIBRATION,
    STATE_FORWARD_HOLD,
    STATE_YOLO_TRACKING,
    STATE_EMERGENCY_BRAKE,
    STATE_SAFETY_REVERSE,
    STATE_DECIDE_TURN,
    STATE_PIVOT_TURN
} robot_state_t;

typedef struct {
    float yaw;
    float omega_z;
    uint16_t dist_left;
    uint16_t dist_right;
    robot_state_t state;
    int pwm_left;
    int pwm_right;
    int yolo_lin;
    int yolo_steer;
    bool yolo_detected;
    int64_t last_yolo_us;
} robot_telemetry_t;

static robot_telemetry_t g_robot_data = {
    .yaw = 0.0f,
    .omega_z = 0.0f,
    .dist_left = 2000,
    .dist_right = 2000,
    .state = STATE_CALIBRATION,
    .pwm_left = 0,
    .pwm_right = 0,
    .yolo_lin = 0,
    .yolo_steer = 0,
    .yolo_detected = false,
    .last_yolo_us = 0
};

static SemaphoreHandle_t g_data_mutex;
static float g_gyro_bias_z = 0.0f;
static vl53l0x_dev_t g_tof_left;
static vl53l0x_dev_t g_tof_right;

// =========================================================================================
// 4. CONTROLADOR DE MOTORES TB6612FNG
// =========================================================================================
static void motor_init(void) {
    gpio_config_t io_conf = {
        .pin_bit_mask = (1ULL << PIN_TB6612_STBY) |
                        (1ULL << PIN_MOTOR_L_IN1) | (1ULL << PIN_MOTOR_L_IN2) |
                        (1ULL << PIN_MOTOR_R_IN1) | (1ULL << PIN_MOTOR_R_IN2),
        .mode = GPIO_MODE_OUTPUT,
        .pull_up_en = GPIO_PULLUP_DISABLE,
        .pull_down_en = GPIO_PULLDOWN_DISABLE,
        .intr_type = GPIO_INTR_DISABLE
    };
    gpio_config(&io_conf);

    ledc_timer_config_t ledc_timer = {
        .speed_mode       = LEDC_TIMER_SPEED_MODE,
        .timer_num        = LEDC_PWM_TIMER,
        .duty_resolution  = LEDC_PWM_RES,
        .freq_hz          = LEDC_PWM_FREQ,
        .clk_cfg          = LEDC_AUTO_CLK
    };
    ledc_timer_config(&ledc_timer);

    ledc_channel_config_t ledc_ch_l = {
        .speed_mode     = LEDC_TIMER_SPEED_MODE,
        .channel        = LEDC_CH_LEFT,
        .timer_sel      = LEDC_PWM_TIMER,
        .intr_type      = LEDC_INTR_DISABLE,
        .gpio_num       = PIN_MOTOR_L_PWM,
        .duty           = 0,
        .hpoint         = 0
    };
    ledc_channel_config(&ledc_ch_l);

    ledc_channel_config_t ledc_ch_r = {
        .speed_mode     = LEDC_TIMER_SPEED_MODE,
        .channel        = LEDC_CH_RIGHT,
        .timer_sel      = LEDC_PWM_TIMER,
        .intr_type      = LEDC_INTR_DISABLE,
        .gpio_num       = PIN_MOTOR_R_PWM,
        .duty           = 0,
        .hpoint         = 0
    };
    ledc_channel_config(&ledc_ch_r);

    gpio_set_level(PIN_TB6612_STBY, 1);
}

static void motor_active_brake(void) {
    gpio_set_level(PIN_MOTOR_L_IN1, 1);
    gpio_set_level(PIN_MOTOR_L_IN2, 1);
    ledc_set_duty(LEDC_TIMER_SPEED_MODE, LEDC_CH_LEFT, 255);
    ledc_update_duty(LEDC_TIMER_SPEED_MODE, LEDC_CH_LEFT);

    gpio_set_level(PIN_MOTOR_R_IN1, 1);
    gpio_set_level(PIN_MOTOR_R_IN2, 1);
    ledc_set_duty(LEDC_TIMER_SPEED_MODE, LEDC_CH_RIGHT, 255);
    ledc_update_duty(LEDC_TIMER_SPEED_MODE, LEDC_CH_RIGHT);
}

static void motor_set_speeds(int left, int right) {
    if (left > 255) left = 255;
    if (left < -255) left = -255;
    if (right > 255) right = 255;
    if (right < -255) right = -255;

    if (left >= 0) {
        gpio_set_level(PIN_MOTOR_L_IN1, 1);
        gpio_set_level(PIN_MOTOR_L_IN2, 0);
        ledc_set_duty(LEDC_TIMER_SPEED_MODE, LEDC_CH_LEFT, left);
    } else {
        gpio_set_level(PIN_MOTOR_L_IN1, 0);
        gpio_set_level(PIN_MOTOR_L_IN2, 1);
        ledc_set_duty(LEDC_TIMER_SPEED_MODE, LEDC_CH_LEFT, -left);
    }
    ledc_update_duty(LEDC_TIMER_SPEED_MODE, LEDC_CH_LEFT);

    if (right >= 0) {
        gpio_set_level(PIN_MOTOR_R_IN1, 1);
        gpio_set_level(PIN_MOTOR_R_IN2, 0);
        ledc_set_duty(LEDC_TIMER_SPEED_MODE, LEDC_CH_RIGHT, right);
    } else {
        gpio_set_level(PIN_MOTOR_R_IN1, 0);
        gpio_set_level(PIN_MOTOR_R_IN2, 1);
        ledc_set_duty(LEDC_TIMER_SPEED_MODE, LEDC_CH_RIGHT, -right);
    }
    ledc_update_duty(LEDC_TIMER_SPEED_MODE, LEDC_CH_RIGHT);
}

// =========================================================================================
// 5. I2C MASTER, MPU6050 Y SENSORES ToF VL53L0X
// =========================================================================================
static esp_err_t i2c_master_init(void) {
    i2c_config_t conf = {
        .mode = I2C_MODE_MASTER,
        .sda_io_num = I2C_MASTER_SDA_IO,
        .sda_pullup_en = GPIO_PULLUP_ENABLE,
        .scl_io_num = I2C_MASTER_SCL_IO,
        .scl_pullup_en = GPIO_PULLUP_ENABLE,
        .master.clk_speed = I2C_MASTER_FREQ_HZ,
    };
    i2c_param_config(I2C_MASTER_NUM, &conf);
    return i2c_driver_install(I2C_MASTER_NUM, conf.mode, 0, 0, 0);
}

static void mpu6050_init(void) {
    uint8_t cmd_wake[2] = {0x6B, 0x00};
    i2c_master_write_to_device(I2C_MASTER_NUM, MPU6050_ADDR, cmd_wake, sizeof(cmd_wake), pdMS_TO_TICKS(100));

    uint8_t cmd_scale[2] = {0x1B, 0x08}; // +/- 500 dps
    i2c_master_write_to_device(I2C_MASTER_NUM, MPU6050_ADDR, cmd_scale, sizeof(cmd_scale), pdMS_TO_TICKS(100));
}

static float mpu6050_read_gyro_z(void) {
    uint8_t reg = 0x47;
    uint8_t data[2] = {0};
    if (i2c_master_write_read_device(I2C_MASTER_NUM, MPU6050_ADDR, &reg, 1, data, 2, pdMS_TO_TICKS(20)) == ESP_OK) {
        int16_t raw = (int16_t)((data[0] << 8) | data[1]);
        return ((float)raw) / 65.5f;
    }
    return 0.0f;
}

static void vl53l0x_hardware_boot(void) {
    gpio_config_t io_conf = {
        .pin_bit_mask = (1ULL << PIN_XSHUT_LEFT) | (1ULL << PIN_XSHUT_RIGHT),
        .mode = GPIO_MODE_OUTPUT,
        .pull_up_en = GPIO_PULLUP_DISABLE,
        .pull_down_en = GPIO_PULLDOWN_DISABLE,
        .intr_type = GPIO_INTR_DISABLE
    };
    gpio_config(&io_conf);

    gpio_set_level(PIN_XSHUT_LEFT, 0);
    gpio_set_level(PIN_XSHUT_RIGHT, 0);
    vTaskDelay(pdMS_TO_TICKS(20));

    bool l_ok = vl53l0x_init_continuous(&g_tof_left, I2C_MASTER_NUM, PIN_XSHUT_LEFT, VL53L0X_ADDR_LEFT);
    bool r_ok = vl53l0x_init_continuous(&g_tof_right, I2C_MASTER_NUM, PIN_XSHUT_RIGHT, VL53L0X_ADDR_RIGHT);
    ESP_LOGI(TAG, "VL53L0X L(0x%02X)=%s, R(0x%02X)=%s",
             VL53L0X_ADDR_LEFT, l_ok ? "OK" : "ERR",
             VL53L0X_ADDR_RIGHT, r_ok ? "OK" : "ERR");
}

// =========================================================================================
// 6. TAREAS FREERTOS (SENSORES, UART YOLO, CONTROL Y TELEMETRIA)
// =========================================================================================
static void parse_yolo_line(const char *line) {
    int lin = 0, str = 0, det = 0;
    bool updated = false;

    if (strncmp(line, "$YOLO,", 6) == 0) {
        if (sscanf(line + 6, "%d,%d,%d", &lin, &str, &det) == 3) {
            updated = true;
        }
    } else if (strcmp(line, "CMD:STOP") == 0 || strcmp(line, "CMD:ESTOP") == 0) {
        lin = 0; str = 0; det = 0;
        updated = true;
    } else if (strncmp(line, "CMD:", 4) == 0) {
        int steer_ccw = 0;
        if (sscanf(line + 4, "%d,%d", &lin, &steer_ccw) == 2) {
            str = -steer_ccw;
            det = (lin != 0 || steer_ccw != 0) ? 1 : 0;
            updated = true;
        }
    }

    if (updated && xSemaphoreTake(g_data_mutex, pdMS_TO_TICKS(5)) == pdTRUE) {
        g_robot_data.yolo_lin = lin;
        g_robot_data.yolo_steer = str;
        g_robot_data.yolo_detected = (det == 1);
        g_robot_data.last_yolo_us = esp_timer_get_time();
        xSemaphoreGive(g_data_mutex);
    }
}

static void task_uart_yolo(void *pvParameters) {
    uart_driver_install(UART_NUM_0, 512, 0, 0, NULL, 0);
    char rx_line[64];
    size_t idx = 0;
    uint8_t byte_in = 0;

    while (1) {
        int len = uart_read_bytes(UART_NUM_0, &byte_in, 1, pdMS_TO_TICKS(20));
        if (len > 0) {
            if (byte_in == '\n' || byte_in == '\r') {
                if (idx > 0) {
                    rx_line[idx] = '\0';
                    parse_yolo_line(rx_line);
                    idx = 0;
                }
            } else if (idx < sizeof(rx_line) - 1) {
                rx_line[idx++] = (char)byte_in;
            } else {
                idx = 0;
            }
        }
    }
}

static void task_sensors(void *pvParameters) {
    TickType_t xLastWakeTime = xTaskGetTickCount();
    int64_t last_time = esp_timer_get_time();

    while (1) {
        vTaskDelayUntil(&xLastWakeTime, pdMS_TO_TICKS(10)); // 100 Hz

        int64_t now = esp_timer_get_time();
        float dt = (float)(now - last_time) / 1000000.0f;
        last_time = now;

        float omega = mpu6050_read_gyro_z() - g_gyro_bias_z;
        if (fabsf(omega) < 0.25f) omega = 0.0f;

        uint16_t dl = vl53l0x_read_nonblocking(&g_tof_left);
        uint16_t dr = vl53l0x_read_nonblocking(&g_tof_right);

        if (xSemaphoreTake(g_data_mutex, pdMS_TO_TICKS(5)) == pdTRUE) {
            g_robot_data.omega_z = omega;
            g_robot_data.yaw += omega * dt;
            g_robot_data.dist_left = dl;
            g_robot_data.dist_right = dr;
            xSemaphoreGive(g_data_mutex);
        }
    }
}

static void task_control(void *pvParameters) {
    TickType_t xLastWakeTime = xTaskGetTickCount();
    robot_state_t state = STATE_FORWARD_HOLD;

    float target_heading = 0.0f;
    float target_turn_angle = 0.0f;
    float integral_error = 0.0f;
    const float Kp = 3.2f;
    const float Ki = 0.08f;
    int state_counter = 0;

    while (1) {
        vTaskDelayUntil(&xLastWakeTime, pdMS_TO_TICKS(20)); // 50 Hz

        float current_yaw = 0.0f;
        uint16_t dist_l = 2000, dist_r = 2000;
        int y_lin = 0, y_str = 0;
        bool y_det = false;
        int64_t y_last_us = 0;

        if (xSemaphoreTake(g_data_mutex, pdMS_TO_TICKS(5)) == pdTRUE) {
            current_yaw = g_robot_data.yaw;
            dist_l = g_robot_data.dist_left;
            dist_r = g_robot_data.dist_right;
            y_lin = g_robot_data.yolo_lin;
            y_str = g_robot_data.yolo_steer;
            y_det = g_robot_data.yolo_detected;
            y_last_us = g_robot_data.last_yolo_us;
            xSemaphoreGive(g_data_mutex);
        }

        int64_t now_us = esp_timer_get_time();
        bool yolo_active = y_det && ((now_us - y_last_us) < YOLO_WATCHDOG_US);

        // Capa Suprema ToF (prioridad sobre YOLO)
        if (state != STATE_EMERGENCY_BRAKE && state != STATE_SAFETY_REVERSE && state != STATE_PIVOT_TURN) {
            if (dist_l < DIST_CRITICAL_MM || dist_r < DIST_CRITICAL_MM) {
                motor_active_brake();
                state_counter = 0;
                state = STATE_EMERGENCY_BRAKE;
            } else if (dist_l < DIST_BRAKE_MM || dist_r < DIST_BRAKE_MM) {
                motor_active_brake();
                state = STATE_DECIDE_TURN;
            }
        }

        int pwmL = 0, pwmR = 0;

        switch (state) {
            case STATE_FORWARD_HOLD: {
                if (yolo_active) {
                    state = STATE_YOLO_TRACKING;
                    break;
                }
                float error = target_heading - current_yaw;
                integral_error += error * 0.02f;
                if (integral_error > 50.0f) integral_error = 50.0f;
                if (integral_error < -50.0f) integral_error = -50.0f;

                float correction = (Kp * error) + (Ki * integral_error);
                pwmL = (int)(BASE_PWM - correction);
                pwmR = (int)(BASE_PWM + correction);
                if (pwmL < MIN_PWM) pwmL = MIN_PWM;
                if (pwmR < MIN_PWM) pwmR = MIN_PWM;
                motor_set_speeds(pwmL, pwmR);
                break;
            }

            case STATE_YOLO_TRACKING: {
                if (!yolo_active) {
                    motor_set_speeds(0, 0);
                    target_heading = current_yaw;
                    integral_error = 0.0f;
                    state = STATE_FORWARD_HOLD;
                    break;
                }
                pwmL = y_lin + y_str;
                pwmR = y_lin - y_str;
                motor_set_speeds(pwmL, pwmR);
                target_heading = current_yaw;
                break;
            }

            case STATE_EMERGENCY_BRAKE: {
                motor_active_brake();
                state_counter++;
                if (state_counter >= 3) {
                    state_counter = 0;
                    state = STATE_SAFETY_REVERSE;
                }
                break;
            }

            case STATE_SAFETY_REVERSE: {
                pwmL = -BASE_PWM;
                pwmR = -BASE_PWM;
                motor_set_speeds(pwmL, pwmR);
                state_counter++;
                if (state_counter >= 12) {
                    motor_active_brake();
                    state = STATE_DECIDE_TURN;
                }
                break;
            }

            case STATE_DECIDE_TURN: {
                motor_active_brake();
                bool turn_left = (dist_l > dist_r);
                target_turn_angle = current_yaw + (turn_left ? 90.0f : -90.0f);
                state_counter = 0;
                state = STATE_PIVOT_TURN;
                break;
            }

            case STATE_PIVOT_TURN: {
                float turn_err = target_turn_angle - current_yaw;
                if (turn_err > 0.0f) {
                    pwmL = -BASE_PWM; pwmR = BASE_PWM;
                } else {
                    pwmL = BASE_PWM; pwmR = -BASE_PWM;
                }
                motor_set_speeds(pwmL, pwmR);

                state_counter++;
                if (fabsf(turn_err) <= TURN_TOLERANCE_DEG || state_counter >= 125) {
                    motor_active_brake();
                    target_heading = current_yaw;
                    integral_error = 0.0f;
                    state = STATE_FORWARD_HOLD;
                }
                break;
            }

            default:
                state = STATE_FORWARD_HOLD;
                break;
        }

        if (xSemaphoreTake(g_data_mutex, pdMS_TO_TICKS(5)) == pdTRUE) {
            g_robot_data.state = state;
            g_robot_data.pwm_left = pwmL;
            g_robot_data.pwm_right = pwmR;
            xSemaphoreGive(g_data_mutex);
        }
    }
}

static void task_telemetry(void *pvParameters) {
    TickType_t xLastWakeTime = xTaskGetTickCount();
    const char *state_names[] = {"CALIB", "FWD_HOLD", "YOLO_TRACK", "EMG_BRAKE", "REVERSE", "DECIDE_TURN", "PIVOT_TURN"};

    while (1) {
        vTaskDelayUntil(&xLastWakeTime, pdMS_TO_TICKS(20)); // 50 Hz

        robot_telemetry_t snap;
        if (xSemaphoreTake(g_data_mutex, pdMS_TO_TICKS(5)) == pdTRUE) {
            snap = g_robot_data;
            xSemaphoreGive(g_data_mutex);

            printf("$TELEM,%lld,%s,%.2f,%.2f,%u,%u,%d,%d,%d\n",
                   esp_timer_get_time() / 1000,
                   state_names[snap.state],
                   snap.yaw,
                   snap.omega_z,
                   snap.dist_left,
                   snap.dist_right,
                   snap.pwm_left,
                   snap.pwm_right,
                   snap.yolo_detected ? 1 : 0);
        }
    }
}

void app_main(void) {
    ESP_LOGI(TAG, "=== SISTEMA EMBEBIDO ROBOT AUTONOMO + YOLO + ToF (ESP-IDF) ===");

    g_data_mutex = xSemaphoreCreateMutex();

    ESP_ERROR_CHECK(i2c_master_init());
    motor_init();
    mpu6050_init();
    vl53l0x_hardware_boot();

    ESP_LOGI(TAG, "Calibrando MPU6050 en reposo (2 s)...");
    float sum = 0.0f;
    for (int i = 0; i < 200; i++) {
        sum += mpu6050_read_gyro_z();
        vTaskDelay(pdMS_TO_TICKS(10));
    }
    g_gyro_bias_z = sum / 200.0f;
    ESP_LOGI(TAG, "Gyro Z Bias: %.3f deg/s", g_gyro_bias_z);

    xTaskCreatePinnedToCore(task_sensors,   "task_sensors",   4096, NULL, 5, NULL, 0);
    xTaskCreatePinnedToCore(task_uart_yolo, "task_uart_yolo", 3072, NULL, 4, NULL, 0);
    xTaskCreatePinnedToCore(task_telemetry, "task_telemetry", 3072, NULL, 2, NULL, 0);
    xTaskCreatePinnedToCore(task_control,   "task_control",   4096, NULL, 6, NULL, 1);
}
