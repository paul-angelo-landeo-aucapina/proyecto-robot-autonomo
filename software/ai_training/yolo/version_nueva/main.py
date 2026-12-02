"""
PROYECTO: Robot Movil Autonomo con Estabilizacion Inercial, Evasion ToF y Vision YOLO
ENTORNO: MicroPython en ESP32 / ESP32-S3

Ejecuta:
  - Heading Hold con Controlador PI mediante MPU6050 a 100 Hz
  - Percepcion frontal ToF con 2x VL53L0X (capa suprema de seguridad <180 mm / <80 mm)
  - Integracion serie no bloqueante desde camara YOLO ($YOLO,lin,steer,det o CMD:lin,steer)
  - Active braking por hardware en TB6612FNG + telemetria $TELEM a 50 Hz
"""

from machine import Pin, I2C
import sys
import time
import uselect
from tb6612 import TB6612MotorDriver
from mpu6050 import MPU6050
from vl53l0x import VL53L0XSensor

# Constantes operativas
BASE_PWM = 160
MIN_PWM = 110
MAX_PWM = 255
DIST_CRITICAL_MM = 80
DIST_BRAKE_MM = 180
TIME_REVERSE_MS = 250
TURN_TOLERANCE_DEG = 3.0
YOLO_WATCHDOG_MS = 800

KP = 3.2
KI = 0.08
INTEGRAL_MAX = 50.0


def clamp(val, min_v, max_v):
    return max(min_v, min(max_v, val))


def main():
    print("=== INICIALIZANDO ROBOT AUTONOMO + YOLO + ToF (MicroPython) ===")

    # 1. I2C Bus @ 400 kHz (ESP32: SDA=21, SCL=22)
    i2c = I2C(0, scl=Pin(22), sda=Pin(21), freq=400000)

    # 2. Driver de Motores TB6612FNG
    driver = TB6612MotorDriver(stby=4, ain1=25, ain2=26, pwma=27, bin1=14, bin2=12, pwmb=13, freq=20000)
    driver.coast()

    # 3. Sensores ToF VL53L0X con pines XSHUT (18 y 19)
    tof_left = VL53L0XSensor(i2c, xshut_pin=18, target_addr=0x30)
    tof_right = VL53L0XSensor(i2c, xshut_pin=19, target_addr=0x31)
    tof_left.power_on_and_init()
    tof_right.power_on_and_init()
    print("[INIT] Sensores ToF VL53L0X inicializados.")

    # 4. IMU MPU6050
    imu = MPU6050(i2c, addr=0x68)
    print("[CALIB] Calibrando MPU6050 en reposo durante 2 segundos...")
    bias = imu.calibrate(duration_sec=2.0)
    print(f"[CALIB] Calibracion lista. Bias Gyro Z: {bias:.3f} deg/s")

    # 5. Polling no bloqueante de stdin (USB Serial desde script YOLO Python)
    poller = uselect.poll()
    poller.register(sys.stdin, uselect.POLLIN)
    rx_buf = ""

    yolo_lin = 0
    yolo_steer = 0
    yolo_detected = False
    last_yolo_ms = 0

    state = "FORWARD_HOLD"
    yaw = 0.0
    omega_z = 0.0
    target_heading = 0.0
    target_turn_angle = 0.0
    integral_error = 0.0

    last_imu_us = time.ticks_us()
    last_telem_ms = time.ticks_ms()
    state_timer_ms = time.ticks_ms()

    pwmL = 0
    pwmR = 0
    dist_l = 2000
    dist_r = 2000

    while True:
        now_us = time.ticks_us()
        now_ms = time.ticks_ms()

        # A. Leer comandos YOLO por Serial sin bloquear
        while poller.poll(0):
            ch = sys.stdin.read(1)
            if not ch:
                break
            if ch in ("\n", "\r"):
                line = rx_buf.strip()
                rx_buf = ""
                if line.startswith("$YOLO,"):
                    parts = line[6:].split(",")
                    if len(parts) == 3:
                        try:
                            yolo_lin = int(clamp(int(parts[0]), -255, 255))
                            yolo_steer = int(clamp(int(parts[1]), -255, 255))
                            yolo_detected = (int(parts[2]) == 1)
                            last_yolo_ms = now_ms
                        except ValueError:
                            pass
                elif line in ("CMD:STOP", "CMD:ESTOP"):
                    yolo_lin = 0
                    yolo_steer = 0
                    yolo_detected = False
                    driver.active_brake()
                elif line.startswith("CMD:"):
                    parts = line[4:].split(",")
                    if len(parts) >= 2:
                        try:
                            lin = int(parts[0])
                            steer_ccw = int(parts[1])
                            yolo_lin = int(clamp(lin, -255, 255))
                            yolo_steer = int(clamp(-steer_ccw, -255, 255))
                            yolo_detected = (lin != 0 or steer_ccw != 0)
                            last_yolo_ms = now_ms
                        except ValueError:
                            pass
            elif len(rx_buf) < 60:
                rx_buf += ch
            else:
                rx_buf = ""

        # B. Bucle Inercial a 100 Hz (dt = 10 ms) + Lectura ToF no bloqueante
        dt_us = time.ticks_diff(now_us, last_imu_us)
        if dt_us >= 10000:
            last_imu_us = now_us
            dt_sec = dt_us / 1000000.0
            omega_z = imu.get_gyro_z()
            if abs(omega_z) < 0.25:
                omega_z = 0.0
            yaw += omega_z * dt_sec

            dist_l = tof_left.read_distance_mm()
            dist_r = tof_right.read_distance_mm()

        # C. Capa Suprema de Seguridad ToF (prioridad sobre YOLO)
        if state not in ("EMERGENCY_BRAKE", "SAFETY_REVERSE", "PIVOT_TURN"):
            if dist_l < DIST_CRITICAL_MM or dist_r < DIST_CRITICAL_MM:
                driver.active_brake()
                pwmL, pwmR = 0, 0
                state_timer_ms = now_ms
                state = "EMERGENCY_BRAKE"
            elif dist_l < DIST_BRAKE_MM or dist_r < DIST_BRAKE_MM:
                driver.active_brake()
                pwmL, pwmR = 0, 0
                state = "DECIDE_TURN"

        # D. Maquina de Estados
        if state == "FORWARD_HOLD":
            if yolo_detected and time.ticks_diff(now_ms, last_yolo_ms) < YOLO_WATCHDOG_MS:
                state = "YOLO_TRACKING"
            else:
                err = target_heading - yaw
                integral_error = clamp(integral_error + (err * 0.01), -INTEGRAL_MAX, INTEGRAL_MAX)
                correction = (KP * err) + (KI * integral_error)

                pwmL = int(clamp(BASE_PWM - correction, MIN_PWM, MAX_PWM))
                pwmR = int(clamp(BASE_PWM + correction, MIN_PWM, MAX_PWM))
                driver.set_speeds(pwmL, pwmR)

        elif state == "YOLO_TRACKING":
            if not yolo_detected or time.ticks_diff(now_ms, last_yolo_ms) > YOLO_WATCHDOG_MS:
                driver.coast()
                pwmL, pwmR = 0, 0
                target_heading = yaw
                integral_error = 0.0
                state = "FORWARD_HOLD"
            else:
                pwmL = int(clamp(yolo_lin + yolo_steer, -255, 255))
                pwmR = int(clamp(yolo_lin - yolo_steer, -255, 255))
                driver.set_speeds(pwmL, pwmR)
                target_heading = yaw

        elif state == "EMERGENCY_BRAKE":
            driver.active_brake()
            if time.ticks_diff(now_ms, state_timer_ms) >= 50:
                state_timer_ms = now_ms
                state = "SAFETY_REVERSE"

        elif state == "SAFETY_REVERSE":
            driver.set_speeds(-BASE_PWM, -BASE_PWM)
            pwmL, pwmR = -BASE_PWM, -BASE_PWM
            if time.ticks_diff(now_ms, state_timer_ms) >= TIME_REVERSE_MS:
                driver.active_brake()
                state = "DECIDE_TURN"

        elif state == "DECIDE_TURN":
            driver.active_brake()
            turn_left = (dist_l > dist_r)
            turn_deg = 90.0 if turn_left else -90.0
            target_turn_angle = yaw + turn_deg
            state_timer_ms = now_ms
            state = "PIVOT_TURN"

        elif state == "PIVOT_TURN":
            turn_err = target_turn_angle - yaw
            if turn_err > 0:
                driver.set_speeds(-BASE_PWM, BASE_PWM)
                pwmL, pwmR = -BASE_PWM, BASE_PWM
            else:
                driver.set_speeds(BASE_PWM, -BASE_PWM)
                pwmL, pwmR = BASE_PWM, -BASE_PWM

            if abs(turn_err) <= TURN_TOLERANCE_DEG or time.ticks_diff(now_ms, state_timer_ms) > 2500:
                driver.active_brake()
                time.sleep_ms(30)
                target_heading = yaw
                integral_error = 0.0
                state = "FORWARD_HOLD"

        # E. Telemetria a 50 Hz
        if time.ticks_diff(now_ms, last_telem_ms) >= 20:
            last_telem_ms = now_ms
            yolo_flag = 1 if yolo_detected else 0
            print(f"$TELEM,{now_ms},{state},{yaw:.2f},{omega_z:.2f},{dist_l},{dist_r},{pwmL},{pwmR},{yolo_flag}")


if __name__ == "__main__":
    main()
