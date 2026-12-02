/**
 * =========================================================================================
 * PROYECTO: Robot Movil Autonomo con Estabilizacion Inercial, ToF y Vision YOLO
 * ENTORNO: micro-ROS (ROS 2 Humble / Iron / Jazzy) sobre ESP32 / ESP32-S3
 *
 * Publica Topicos ROS 2:
 *   - /imu/data_raw (sensor_msgs/msg/Imu)
 *   - /distance/left (sensor_msgs/msg/Range)
 *   - /distance/right (sensor_msgs/msg/Range)
 *   - /robot/telemetry (std_msgs/msg/String)
 * Suscribe a:
 *   - /cmd_vel (geometry_msgs/msg/Twist) -> Velocidades desde YOLO tracker / teleoperacion
 * Seguridad Hardware:
 *   - Los 2x VL53L0X tienen prioridad suprema: < 180 mm frena/evade, < 80 mm retrocede.
 * =========================================================================================
 */

#include <Arduino.h>
#include <Wire.h>
#include <VL53L0X.h>
#include <micro_ros_arduino.h>
#include <rcl/rcl.h>
#include <rcl/error_handling.h>
#include <rclc/rclc.h>
#include <rclc/executor.h>
#include <sensor_msgs/msg/imu.h>
#include <sensor_msgs/msg/range.h>
#include <std_msgs/msg/string.h>
#include <geometry_msgs/msg/twist.h>

#define RCCHECK(fn) { rcl_ret_t temp_rc = fn; if ((temp_rc != RCL_RET_OK)) { activeBrake(); } }

// Pines Hardware (ESP32 y ESP32-S3)
#if defined(CONFIG_IDF_TARGET_ESP32S3)
    #define PIN_I2C_SDA        8
    #define PIN_I2C_SCL        9
    #define PIN_XSHUT_LEFT     10
    #define PIN_XSHUT_RIGHT    11
    #define PIN_STBY           47
    #define PIN_AIN1           17
    #define PIN_AIN2           18
    #define PIN_PWMA           16
    #define PIN_BIN1           41
    #define PIN_BIN2           40
    #define PIN_PWMB           42
    #define VL53L0X_ADDR_LEFT  0x30
    #define VL53L0X_ADDR_RIGHT 0x29
#else
    #define PIN_I2C_SDA        21
    #define PIN_I2C_SCL        22
    #define PIN_XSHUT_LEFT     18
    #define PIN_XSHUT_RIGHT    19
    #define PIN_STBY           4
    #define PIN_AIN1           25
    #define PIN_AIN2           26
    #define PIN_PWMA           27
    #define PIN_BIN1           14
    #define PIN_BIN2           12
    #define PIN_PWMB           13
    #define VL53L0X_ADDR_LEFT  0x30
    #define VL53L0X_ADDR_RIGHT 0x31
#endif

#define MPU6050_ADDR       0x68
#define PWM_FREQ           20000
#define PWM_RES            8
#define PWM_CH_L           0
#define PWM_CH_R           1
#define DIST_CRITICAL_MM   80
#define DIST_BRAKE_MM      180
#define CMD_VEL_TIMEOUT_MS 800

// ROS 2 Entidades
rclc_support_t support;
rcl_allocator_t allocator;
rcl_node_t node;
rcl_publisher_t pub_imu;
rcl_publisher_t pub_range_left;
rcl_publisher_t pub_range_right;
rcl_publisher_t pub_telemetry;
rcl_subscription_t sub_cmd_vel;
rcl_timer_t timer_telemetry;
rclc_executor_t executor;

sensor_msgs__msg__Imu msg_imu;
sensor_msgs__msg__Range msg_range_l;
sensor_msgs__msg__Range msg_range_r;
std_msgs__msg__String msg_telemetry;
geometry_msgs__msg__Twist msg_cmd_vel;

char telem_buffer[128];

VL53L0X sensorLeft;
VL53L0X sensorRight;
bool sensorLeftOk = false;
bool sensorRightOk = false;

uint16_t distLeftMm = 2000;
uint16_t distRightMm = 2000;
float gyroZOffset = 0.0f;
float omegaZDegS = 0.0f;

float cmdLinearX = 0.0f;
float cmdAngularZ = 0.0f;
unsigned long lastCmdVelMs = 0;

void setMotorPWM(uint8_t pin, uint8_t ch, int val) {
    val = constrain(val, 0, 255);
#if ESP_ARDUINO_VERSION >= ESP_ARDUINO_VERSION_VAL(3, 0, 0)
    ledcWrite(pin, val);
#else
    ledcWrite(ch, val);
#endif
}

void activeBrake() {
    digitalWrite(PIN_AIN1, HIGH); digitalWrite(PIN_AIN2, HIGH); setMotorPWM(PIN_PWMA, PWM_CH_L, 255);
    digitalWrite(PIN_BIN1, HIGH); digitalWrite(PIN_BIN2, HIGH); setMotorPWM(PIN_PWMB, PWM_CH_R, 255);
}

void driveMotors(int leftPwm, int rightPwm) {
    leftPwm = constrain(leftPwm, -255, 255);
    rightPwm = constrain(rightPwm, -255, 255);

    digitalWrite(PIN_AIN1, leftPwm >= 0 ? HIGH : LOW);
    digitalWrite(PIN_AIN2, leftPwm >= 0 ? LOW : HIGH);
    setMotorPWM(PIN_PWMA, PWM_CH_L, abs(leftPwm));

    digitalWrite(PIN_BIN1, rightPwm >= 0 ? HIGH : LOW);
    digitalWrite(PIN_BIN2, rightPwm >= 0 ? LOW : HIGH);
    setMotorPWM(PIN_PWMB, PWM_CH_R, abs(rightPwm));
}

void setupMotors() {
    pinMode(PIN_STBY, OUTPUT);
    pinMode(PIN_AIN1, OUTPUT); pinMode(PIN_AIN2, OUTPUT);
    pinMode(PIN_BIN1, OUTPUT); pinMode(PIN_BIN2, OUTPUT);
#if ESP_ARDUINO_VERSION >= ESP_ARDUINO_VERSION_VAL(3, 0, 0)
    ledcAttach(PIN_PWMA, PWM_FREQ, PWM_RES);
    ledcAttach(PIN_PWMB, PWM_FREQ, PWM_RES);
#else
    ledcSetup(PWM_CH_L, PWM_FREQ, PWM_RES); ledcAttachPin(PIN_PWMA, PWM_CH_L);
    ledcSetup(PWM_CH_R, PWM_FREQ, PWM_RES); ledcAttachPin(PIN_PWMB, PWM_CH_R);
#endif
    digitalWrite(PIN_STBY, HIGH);
    activeBrake();
}

float readGyroZ() {
    Wire.beginTransmission(MPU6050_ADDR);
    Wire.write(0x47);
    Wire.endTransmission(false);
    Wire.requestFrom((uint8_t)MPU6050_ADDR, (uint8_t)2, (uint8_t)true);
    if (Wire.available() >= 2) {
        int16_t rawZ = (Wire.read() << 8) | Wire.read();
        return ((float)rawZ) / 65.5f;
    }
    return 0.0f;
}

void setupSensors() {
    Wire.begin(PIN_I2C_SDA, PIN_I2C_SCL, 400000);

    Wire.beginTransmission(MPU6050_ADDR);
    Wire.write(0x6B); Wire.write(0x00);
    Wire.endTransmission(true);
    Wire.beginTransmission(MPU6050_ADDR);
    Wire.write(0x1B); Wire.write(0x08);
    Wire.endTransmission(true);

    float sum = 0.0f;
    for (int i = 0; i < 150; i++) { sum += readGyroZ(); delay(10); }
    gyroZOffset = sum / 150.0f;

    pinMode(PIN_XSHUT_LEFT, OUTPUT);
    pinMode(PIN_XSHUT_RIGHT, OUTPUT);
    digitalWrite(PIN_XSHUT_LEFT, LOW);
    digitalWrite(PIN_XSHUT_RIGHT, LOW);
    delay(20);

    digitalWrite(PIN_XSHUT_LEFT, HIGH);
    delay(15);
    sensorLeft.setBus(&Wire);
    if (sensorLeft.init()) {
        sensorLeft.setAddress(VL53L0X_ADDR_LEFT);
        sensorLeft.setTimeout(50);
        sensorLeft.startContinuous(30);
        sensorLeftOk = true;
    }

    digitalWrite(PIN_XSHUT_RIGHT, HIGH);
    delay(15);
    sensorRight.setBus(&Wire);
    if (sensorRight.init()) {
        if (VL53L0X_ADDR_RIGHT != 0x29) sensorRight.setAddress(VL53L0X_ADDR_RIGHT);
        sensorRight.setTimeout(50);
        sensorRight.startContinuous(30);
        sensorRightOk = true;
    }
}

void updateToFNonBlocking() {
    if (sensorLeftOk && (sensorLeft.readReg(VL53L0X::RESULT_INTERRUPT_STATUS) & 0x07) != 0) {
        uint16_t l = sensorLeft.readRangeContinuousMillimeters();
        if (!sensorLeft.timeoutOccurred()) distLeftMm = (l >= 20 && l < 8190) ? l : 2000;
    }
    if (sensorRightOk && (sensorRight.readReg(VL53L0X::RESULT_INTERRUPT_STATUS) & 0x07) != 0) {
        uint16_t r = sensorRight.readRangeContinuousMillimeters();
        if (!sensorRight.timeoutOccurred()) distRightMm = (r >= 20 && r < 8190) ? r : 2000;
    }
}

void cmdVelCallback(const void *msgin) {
    const geometry_msgs__msg__Twist *msg = (const geometry_msgs__msg__Twist *)msgin;
    cmdLinearX = (float)msg->linear.x;
    cmdAngularZ = (float)msg->angular.z;
    lastCmdVelMs = millis();
}

void timerCallback(rcl_timer_t *timer, int64_t last_call_time) {
    if (timer == NULL) return;

    updateToFNonBlocking();
    omegaZDegS = readGyroZ() - gyroZOffset;

    // 1. Publicar sensores ToF (metros)
    msg_range_l.range = (float)distLeftMm / 1000.0f;
    msg_range_r.range = (float)distRightMm / 1000.0f;
    rcl_publish(&pub_range_left, &msg_range_l, NULL);
    rcl_publish(&pub_range_right, &msg_range_r, NULL);

    // 2. Publicar IMU (rad/s en Z)
    msg_imu.angular_velocity.z = omegaZDegS * (PI / 180.0f);
    rcl_publish(&pub_imu, &msg_imu, NULL);

    // 3. Control motor con Subsumption ToF sobre /cmd_vel (YOLO)
    const char *modeStr = "IDLE";
    if (distLeftMm < DIST_CRITICAL_MM || distRightMm < DIST_CRITICAL_MM) {
        driveMotors(-150, -150);
        modeStr = "TOF_REVERSE";
    } else if (distLeftMm < DIST_BRAKE_MM || distRightMm < DIST_BRAKE_MM) {
        if (distLeftMm > distRightMm) driveMotors(-150, 150);
        else driveMotors(150, -150);
        modeStr = "TOF_EVADE";
    } else if (millis() - lastCmdVelMs <= CMD_VEL_TIMEOUT_MS) {
        int basePwm = (int)constrain(cmdLinearX / 0.35f * 200.0f, -220.0f, 220.0f);
        int steerPwm = (int)constrain(cmdAngularZ / 1.5f * 120.0f, -130.0f, 130.0f);
        driveMotors(basePwm - steerPwm, basePwm + steerPwm);
        modeStr = "CMD_VEL_YOLO";
    } else {
        activeBrake();
        modeStr = "WATCHDOG_STOP";
    }

    snprintf(telem_buffer, sizeof(telem_buffer), "MODE:%s,L:%u,R:%u,GZ:%.2f",
             modeStr, distLeftMm, distRightMm, omegaZDegS);
    msg_telemetry.data.data = telem_buffer;
    msg_telemetry.data.size = strlen(telem_buffer);
    rcl_publish(&pub_telemetry, &msg_telemetry, NULL);
}

void setup() {
    Serial.begin(115200);
    setupMotors();
    setupSensors();

    set_microros_transports();
    allocator = rcl_get_default_allocator();
    RCCHECK(rclc_support_init(&support, 0, NULL, &allocator));
    RCCHECK(rclc_node_init_default(&node, "robot_autonomo_esp32", "", &support));

    RCCHECK(rclc_publisher_init_default(&pub_range_left, &node,
        ROSIDL_GET_MSG_TYPE_SUPPORT(sensor_msgs, msg, Range), "/distance/left"));
    RCCHECK(rclc_publisher_init_default(&pub_range_right, &node,
        ROSIDL_GET_MSG_TYPE_SUPPORT(sensor_msgs, msg, Range), "/distance/right"));
    RCCHECK(rclc_publisher_init_default(&pub_imu, &node,
        ROSIDL_GET_MSG_TYPE_SUPPORT(sensor_msgs, msg, Imu), "/imu/data_raw"));
    RCCHECK(rclc_publisher_init_default(&pub_telemetry, &node,
        ROSIDL_GET_MSG_TYPE_SUPPORT(std_msgs, msg, String), "/robot/telemetry"));

    RCCHECK(rclc_subscription_init_default(&sub_cmd_vel, &node,
        ROSIDL_GET_MSG_TYPE_SUPPORT(geometry_msgs, msg, Twist), "/cmd_vel"));

    // Inicializar metadatos estaticos de Range
    msg_range_l.radiation_type = sensor_msgs__msg__Range__INFRARED;
    msg_range_l.field_of_view = 0.436f; // ~25 deg
    msg_range_l.min_range = 0.02f;
    msg_range_l.max_range = 2.00f;
    msg_range_r = msg_range_l;

    // Temporizador 50 Hz (20 ms)
    RCCHECK(rclc_timer_init_default(&timer_telemetry, &support, RCL_MS_TO_NS(20), timerCallback));

    RCCHECK(rclc_executor_init(&executor, &support.context, 2, &allocator));
    RCCHECK(rclc_executor_add_timer(&executor, &timer_telemetry));
    RCCHECK(rclc_executor_add_subscription(&executor, &sub_cmd_vel, &msg_cmd_vel, &cmdVelCallback, ON_NEW_DATA));
}

void loop() {
    rclc_executor_spin_some(&executor, RCL_MS_TO_NS(10));
}
