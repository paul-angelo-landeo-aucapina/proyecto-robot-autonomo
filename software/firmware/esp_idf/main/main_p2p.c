/**
 * =========================================================================================
 * PROYECTO: Robot Movil Autonomo con Estabilizacion Inercial y Evasion Reactiva
 * ENTORNO: ESP-IDF (C Nativo + FreeRTOS Dual-Core)
 * MODULO: Navegacion Punto a Punto en Piso Plano y Evasion Dinamica
 * =========================================================================================
 */

#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include <math.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/semphr.h"
#include "esp_timer.h"
#include "esp_log.h"
#include "driver/gpio.h"
#include "driver/ledc.h"
#include "driver/i2c.h"
#include "vl53l0x_driver.h"

static const char *TAG = "ROBOT_P2P";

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

#define I2C_MASTER_NUM        I2C_NUM_0
#define MPU6050_ADDR          0x68

#define LEDC_TIMER_SPEED_MODE LEDC_LOW_SPEED_MODE
#define LEDC_PWM_TIMER        LEDC_TIMER_0
#define LEDC_PWM_FREQ         20000
#define LEDC_PWM_RES          LEDC_TIMER_8_BIT
#define LEDC_CH_LEFT          LEDC_CHANNEL_0
#define LEDC_CH_RIGHT         LEDC_CHANNEL_1

#define BASE_PWM              160
#define MIN_PWM               110
#define MAX_PWM               255
#define VELOCIDAD_CALIB_MM_S  220.0f

#define DIST_CRITICAL_MM      80
#define DIST_BRAKE_MM         180
#define GOAL_TOLERANCE_MM     60.0f
#define ANGLE_TOLERANCE_DEG   3.0f

typedef struct {
    float x_mm;
    float y_mm;
} waypoint_t;

static const waypoint_t g_waypoints[] = {
    { 1500.0f,    0.0f },
    { 1500.0f,  800.0f },
    {    0.0f,    0.0f }
};
#define NUM_WAYPOINTS (sizeof(g_waypoints)/sizeof(g_waypoints[0]))

typedef enum {
    STATE_ORIENT_TO_GOAL,
    STATE_NAVIGATE_TO_GOAL,
    STATE_AVOID_OBSTACLE,
    STATE_EMERGENCY_BRAKE,
    STATE_SAFETY_REVERSE,
    STATE_GOAL_REACHED,
    STATE_MISSION_COMPLETE
} p2p_state_t;

typedef struct {
    float x;
    float y;
    float yaw;
    float omega_z;
    uint16_t dist_left;
    uint16_t dist_right;
    p2p_state_t state;
    int pwm_left;
    int pwm_right;
} robot_p2p_data_t;

static robot_p2p_data_t g_nav_data = {
    .x = 0.0f, .y = 0.0f, .yaw = 0.0f, .omega_z = 0.0f,
    .dist_left = 2000, .dist_right = 2000,
    .state = STATE_ORIENT_TO_GOAL, .pwm_left = 0, .pwm_right = 0
};
static SemaphoreHandle_t g_p2p_mutex;
static float g_bias_z = 0.0f;
static vl53l0x_dev_t g_tof_left;
static vl53l0x_dev_t g_tof_right;

static void motor_init(void) {
    gpio_config_t io_conf = {
        .pin_bit_mask = (1ULL << PIN_TB6612_STBY) | (1ULL << PIN_MOTOR_L_IN1) | (1ULL << PIN_MOTOR_L_IN2) |
                        (1ULL << PIN_MOTOR_R_IN1) | (1ULL << PIN_MOTOR_R_IN2),
        .mode = GPIO_MODE_OUTPUT
    };
    gpio_config(&io_conf);

    ledc_timer_config_t ledc_timer = {
        .speed_mode = LEDC_TIMER_SPEED_MODE,
        .timer_num = LEDC_PWM_TIMER,
        .duty_resolution = LEDC_PWM_RES,
        .freq_hz = LEDC_PWM_FREQ,
        .clk_cfg = LEDC_AUTO_CLK
    };
    ledc_timer_config(&ledc_timer);

    ledc_channel_config_t ledc_ch_l = {
        .speed_mode = LEDC_TIMER_SPEED_MODE, .channel = LEDC_CH_LEFT,
        .timer_sel = LEDC_PWM_TIMER, .gpio_num = PIN_MOTOR_L_PWM
    };
    ledc_channel_config(&ledc_ch_l);

    ledc_channel_config_t ledc_ch_r = {
        .speed_mode = LEDC_TIMER_SPEED_MODE, .channel = LEDC_CH_RIGHT,
        .timer_sel = LEDC_PWM_TIMER, .gpio_num = PIN_MOTOR_R_PWM
    };
    ledc_channel_config(&ledc_ch_r);

    gpio_set_level(PIN_TB6612_STBY, 1);
}

static void motor_brake(void) {
    gpio_set_level(PIN_MOTOR_L_IN1, 1);
    gpio_set_level(PIN_MOTOR_L_IN2, 1);
    ledc_set_duty(LEDC_TIMER_SPEED_MODE, LEDC_CH_LEFT, 255);
    ledc_update_duty(LEDC_TIMER_SPEED_MODE, LEDC_CH_LEFT);

    gpio_set_level(PIN_MOTOR_R_IN1, 1);
    gpio_set_level(PIN_MOTOR_R_IN2, 1);
    ledc_set_duty(LEDC_TIMER_SPEED_MODE, LEDC_CH_RIGHT, 255);
    ledc_update_duty(LEDC_TIMER_SPEED_MODE, LEDC_CH_RIGHT);
}

static void motor_drive(int left, int right) {
    if (left > 255) left = 255; else if (left < -255) left = -255;
    if (right > 255) right = 255; else if (right < -255) right = -255;

    gpio_set_level(PIN_MOTOR_L_IN1, left >= 0 ? 1 : 0);
    gpio_set_level(PIN_MOTOR_L_IN2, left >= 0 ? 0 : 1);
    ledc_set_duty(LEDC_TIMER_SPEED_MODE, LEDC_CH_LEFT, abs(left));
    ledc_update_duty(LEDC_TIMER_SPEED_MODE, LEDC_CH_LEFT);

    gpio_set_level(PIN_MOTOR_R_IN1, right >= 0 ? 1 : 0);
    gpio_set_level(PIN_MOTOR_R_IN2, right >= 0 ? 0 : 1);
    ledc_set_duty(LEDC_TIMER_SPEED_MODE, LEDC_CH_RIGHT, abs(right));
    ledc_update_duty(LEDC_TIMER_SPEED_MODE, LEDC_CH_RIGHT);
}

static float normalize_deg(float deg) {
    while (deg > 180.0f) deg -= 360.0f;
    while (deg < -180.0f) deg += 360.0f;
    return deg;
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

static void task_p2p_sensors(void *pvParameters) {
    TickType_t xLastWakeTime = xTaskGetTickCount();
    int64_t last_t = esp_timer_get_time();

    while (1) {
        vTaskDelayUntil(&xLastWakeTime, pdMS_TO_TICKS(10));
        int64_t now = esp_timer_get_time();
        float dt = (float)(now - last_t) / 1000000.0f;
        last_t = now;

        float omega = mpu6050_read_gyro_z() - g_bias_z;
        if (fabsf(omega) < 0.25f) omega = 0.0f;

        uint16_t dl = vl53l0x_read_nonblocking(&g_tof_left);
        uint16_t dr = vl53l0x_read_nonblocking(&g_tof_right);

        if (xSemaphoreTake(g_p2p_mutex, pdMS_TO_TICKS(5)) == pdTRUE) {
            g_nav_data.omega_z = omega;
            g_nav_data.yaw += omega * dt;
            g_nav_data.dist_left = dl;
            g_nav_data.dist_right = dr;
            if (g_nav_data.state == STATE_NAVIGATE_TO_GOAL) {
                float rad = g_nav_data.yaw * (float)(M_PI / 180.0);
                float step = VELOCIDAD_CALIB_MM_S * dt;
                g_nav_data.x += step * cosf(rad);
                g_nav_data.y += step * sinf(rad);
            } else if (g_nav_data.state == STATE_SAFETY_REVERSE) {
                float rad = g_nav_data.yaw * (float)(M_PI / 180.0);
                float step = VELOCIDAD_CALIB_MM_S * dt;
                g_nav_data.x -= step * cosf(rad);
                g_nav_data.y -= step * sinf(rad);
            }
            xSemaphoreGive(g_p2p_mutex);
        }
    }
}

static void task_p2p_control(void *pvParameters) {
    TickType_t xLastWakeTime = xTaskGetTickCount();
    p2p_state_t state = STATE_ORIENT_TO_GOAL;
    int current_wp = 0;
    int state_counter = 0;
    float integral_error = 0.0f;
    float detour_target_deg = 0.0f;
    const float Kp = 3.2f;
    const float Ki = 0.08f;

    while (current_wp < (int)NUM_WAYPOINTS) {
        vTaskDelayUntil(&xLastWakeTime, pdMS_TO_TICKS(20));

        float x = 0, y = 0, yaw = 0;
        uint16_t dl = 2000, dr = 2000;
        if (xSemaphoreTake(g_p2p_mutex, pdMS_TO_TICKS(5)) == pdTRUE) {
            x = g_nav_data.x;
            y = g_nav_data.y;
            yaw = g_nav_data.yaw;
            dl = g_nav_data.dist_left;
            dr = g_nav_data.dist_right;
            xSemaphoreGive(g_p2p_mutex);
        }

        float dx = g_waypoints[current_wp].x_mm - x;
        float dy = g_waypoints[current_wp].y_mm - y;
        float dist_goal = sqrtf(dx * dx + dy * dy);
        float target_heading = atan2f(dy, dx) * (180.0f / (float)M_PI);

        int pwmL = 0, pwmR = 0;

        switch (state) {
            case STATE_ORIENT_TO_GOAL: {
                float err = normalize_deg(target_heading - yaw);
                if (fabsf(err) <= ANGLE_TOLERANCE_DEG) {
                    motor_brake();
                    integral_error = 0.0f;
                    state = STATE_NAVIGATE_TO_GOAL;
                } else if (err > 0.0f) {
                    pwmL = -BASE_PWM; pwmR = BASE_PWM;
                    motor_drive(pwmL, pwmR);
                } else {
                    pwmL = BASE_PWM; pwmR = -BASE_PWM;
                    motor_drive(pwmL, pwmR);
                }
                break;
            }

            case STATE_NAVIGATE_TO_GOAL: {
                if (dist_goal <= GOAL_TOLERANCE_MM) {
                    motor_brake();
                    current_wp++;
                    state = (current_wp >= (int)NUM_WAYPOINTS) ? STATE_MISSION_COMPLETE : STATE_GOAL_REACHED;
                    state_counter = 0;
                    break;
                }
                if (dl < DIST_CRITICAL_MM || dr < DIST_CRITICAL_MM) {
                    motor_brake();
                    state_counter = 0;
                    state = STATE_EMERGENCY_BRAKE;
                    break;
                }
                if (dl < DIST_BRAKE_MM || dr < DIST_BRAKE_MM) {
                    motor_brake();
                    detour_target_deg = yaw + ((dl > dr) ? 70.0f : -70.0f);
                    state_counter = 0;
                    state = STATE_AVOID_OBSTACLE;
                    break;
                }

                float h_err = normalize_deg(target_heading - yaw);
                integral_error += h_err * 0.02f;
                if (integral_error > 50.0f) integral_error = 50.0f;
                if (integral_error < -50.0f) integral_error = -50.0f;

                float correction = (Kp * h_err) + (Ki * integral_error);
                pwmL = (int)(BASE_PWM - correction);
                pwmR = (int)(BASE_PWM + correction);
                motor_drive(pwmL, pwmR);
                break;
            }

            case STATE_AVOID_OBSTACLE: {
                float err = normalize_deg(detour_target_deg - yaw);
                state_counter++;
                if (fabsf(err) <= ANGLE_TOLERANCE_DEG || state_counter >= 75) {
                    motor_brake();
                    state = STATE_ORIENT_TO_GOAL;
                } else if (err > 0.0f) {
                    pwmL = -BASE_PWM; pwmR = BASE_PWM;
                    motor_drive(pwmL, pwmR);
                } else {
                    pwmL = BASE_PWM; pwmR = -BASE_PWM;
                    motor_drive(pwmL, pwmR);
                }
                break;
            }

            case STATE_EMERGENCY_BRAKE: {
                motor_brake();
                state_counter++;
                if (state_counter >= 3) {
                    state_counter = 0;
                    state = STATE_SAFETY_REVERSE;
                }
                break;
            }

            case STATE_SAFETY_REVERSE: {
                pwmL = -BASE_PWM; pwmR = -BASE_PWM;
                motor_drive(pwmL, pwmR);
                state_counter++;
                if (state_counter >= 12) {
                    motor_brake();
                    detour_target_deg = yaw + ((dl > dr) ? 70.0f : -70.0f);
                    state_counter = 0;
                    state = STATE_AVOID_OBSTACLE;
                }
                break;
            }

            case STATE_GOAL_REACHED: {
                motor_brake();
                state_counter++;
                if (state_counter >= 50) {
                    state = STATE_ORIENT_TO_GOAL;
                }
                break;
            }

            default:
                break;
        }

        if (xSemaphoreTake(g_p2p_mutex, pdMS_TO_TICKS(5)) == pdTRUE) {
            g_nav_data.state = state;
            g_nav_data.pwm_left = pwmL;
            g_nav_data.pwm_right = pwmR;
            xSemaphoreGive(g_p2p_mutex);
        }
    }

    motor_brake();
    ESP_LOGI(TAG, "Mision Punto a Punto Completada!");
    vTaskDelete(NULL);
}

void app_main(void) {
    g_p2p_mutex = xSemaphoreCreateMutex();
    i2c_config_t conf = {
        .mode = I2C_MODE_MASTER,
        .sda_io_num = I2C_MASTER_SDA_IO,
        .sda_pullup_en = GPIO_PULLUP_ENABLE,
        .scl_io_num = I2C_MASTER_SCL_IO,
        .scl_pullup_en = GPIO_PULLUP_ENABLE,
        .master.clk_speed = 400000,
    };
    i2c_param_config(I2C_MASTER_NUM, &conf);
    i2c_driver_install(I2C_MASTER_NUM, conf.mode, 0, 0, 0);

    motor_init();

    uint8_t cmd_wake[2] = {0x6B, 0x00};
    i2c_master_write_to_device(I2C_MASTER_NUM, MPU6050_ADDR, cmd_wake, 2, pdMS_TO_TICKS(100));
    uint8_t cmd_scale[2] = {0x1B, 0x08};
    i2c_master_write_to_device(I2C_MASTER_NUM, MPU6050_ADDR, cmd_scale, 2, pdMS_TO_TICKS(100));

    gpio_config_t io_conf = {
        .pin_bit_mask = (1ULL << PIN_XSHUT_LEFT) | (1ULL << PIN_XSHUT_RIGHT),
        .mode = GPIO_MODE_OUTPUT
    };
    gpio_config(&io_conf);
    gpio_set_level(PIN_XSHUT_LEFT, 0);
    gpio_set_level(PIN_XSHUT_RIGHT, 0);
    vTaskDelay(pdMS_TO_TICKS(20));

    vl53l0x_init_continuous(&g_tof_left, I2C_MASTER_NUM, PIN_XSHUT_LEFT, VL53L0X_ADDR_LEFT);
    vl53l0x_init_continuous(&g_tof_right, I2C_MASTER_NUM, PIN_XSHUT_RIGHT, VL53L0X_ADDR_RIGHT);

    float sum = 0.0f;
    for (int i = 0; i < 200; i++) {
        sum += mpu6050_read_gyro_z();
        vTaskDelay(pdMS_TO_TICKS(10));
    }
    g_bias_z = sum / 200.0f;

    xTaskCreatePinnedToCore(task_p2p_sensors, "p2p_sensors", 4096, NULL, 5, NULL, 0);
    xTaskCreatePinnedToCore(task_p2p_control, "p2p_control", 4096, NULL, 6, NULL, 1);
}
