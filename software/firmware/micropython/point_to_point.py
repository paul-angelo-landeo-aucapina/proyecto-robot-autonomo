"""
=========================================================================================
PROYECTO: Robot Movil Autonomo con Estabilizacion Inercial y Evasion Reactiva
ENTORNO: MicroPython (ESP32)
MODULO: Navegacion Punto a Punto en Piso Plano + Evasion de Obstaculos

Permite al robot navegar a traves de una secuencia de coordenadas (X, Y) en milimetros,
compensando la asimetria motriz con el giroscopo MPU6050 y evadiendo barreras con los ToF.
=========================================================================================
"""

from machine import Pin, I2C
import time
import math
from tb6612 import TB6612MotorDriver
from mpu6050 import MPU6050
from vl53l0x import VL53L0XSensor

# Parametros de navegacion en piso plano
BASE_PWM = 160
MIN_PWM = 110
MAX_PWM = 255
VELOCIDAD_CALIB_MM_S = 220.0 # 220 mm/s a PWM 160 en piso plano

DIST_CRITICAL_MM = 80    # Emergencia < 80 mm
DIST_BRAKE_MM = 180       # Zona de frenado reactivo < 180 mm
TIME_REVERSE_MS = 250     # 250 ms retroceso
GOAL_TOLERANCE_MM = 60.0  # Tolerancia de llegada al objetivo
ANGLE_TOLERANCE_DEG = 3.0

KP = 3.2
KI = 0.08
INTEGRAL_MAX = 50.0

# Secuencia de puntos objetivo (Waypoints)
WAYPOINTS = [
    (1500.0,    0.0), # Punto 1: 1.5 m al frente
    (1500.0,  800.0), # Punto 2: 0.8 m derecha
    (   0.0,    0.0)  # Punto 3: Retorno al punto inicial
]

def normalize_angle(deg):
    while deg > 180.0: deg -= 360.0
    while deg < -180.0: deg += 360.0
    return deg

def clamp(val, min_v, max_v):
    return max(min_v, min(max_v, val))

def main():
    print("=== INICIANDO NAVEGACION PUNTO A PUNTO (MicroPython) ===")
    
    i2c = I2C(0, scl=Pin(22), sda=Pin(21), freq=400000)
    driver = TB6612MotorDriver(stby=4, ain1=25, ain2=26, pwma=27, bin1=14, bin2=12, pwmb=13, freq=20000)
    driver.active_brake()
    
    # Sensores ToF
    tof_l = VL53L0XSensor(i2c, xshut_pin=18, target_addr=0x30)
    tof_r = VL53L0XSensor(i2c, xshut_pin=19, target_addr=0x31)
    tof_l.power_on_and_init()
    tof_r.power_on_and_init()
    
    # IMU MPU6050
    imu = MPU6050(i2c, addr=0x68)
    print("[TRAINING] Calibrando sesgo Gyro Z en reposo (2 segundos)...")
    imu.calibrate(duration_sec=2.0)
    
    # Estado del robot
    current_wp_idx = 0
    robot_x = 0.0
    robot_y = 0.0
    yaw = 0.0
    integral_error = 0.0
    state = "ORIENT_TO_GOAL"
    
    last_imu_us = time.ticks_us()
    last_telem_ms = time.ticks_ms()
    state_timer_ms = time.ticks_ms()
    
    pwmL = 0
    pwmR = 0
    detour_angle = 0.0
    dist_l = 2000
    dist_r = 2000
    
    while current_wp_idx < len(WAYPOINTS):
        now_us = time.ticks_us()
        now_ms = time.ticks_ms()
        
        # Objetivo actual
        gx, gy = WAYPOINTS[current_wp_idx]
        dx = gx - robot_x
        dy = gy - robot_y
        dist_to_goal = math.sqrt(dx*dx + dy*dy)
        target_heading_deg = math.degrees(math.atan2(dy, dx))
        
        # -------------------------------------------------------------
        # A. Bucle Inercial a 100 Hz y Odometria
        # -------------------------------------------------------------
        dt_us = time.ticks_diff(now_us, last_imu_us)
        if dt_us >= 10000:
            last_imu_us = now_us
            dt_s = dt_us / 1000000.0
            omega_z = imu.get_gyro_z()
            yaw += omega_z * dt_s
            
            # Integracion de distancia en piso plano
            if state == "NAVIGATE_TO_GOAL":
                rad = math.radians(yaw)
                step = VELOCIDAD_CALIB_MM_S * dt_s
                robot_x += step * math.cos(rad)
                robot_y += step * math.sin(rad)
                
            dist_l = tof_l.read_distance_mm()
            dist_r = tof_r.read_distance_mm()
            
        # -------------------------------------------------------------
        # B. Maquina de Estados de Navegacion
        # -------------------------------------------------------------
        if state == "ORIENT_TO_GOAL":
            err_ang = normalize_angle(target_heading_deg - yaw)
            if abs(err_ang) <= ANGLE_TOLERANCE_DEG:
                driver.active_brake()
                time.sleep_ms(30)
                integral_error = 0.0
                state = "NAVIGATE_TO_GOAL"
            elif err_ang > 0:
                driver.set_speeds(-BASE_PWM, BASE_PWM)
                pwmL, pwmR = -BASE_PWM, BASE_PWM
            else:
                driver.set_speeds(BASE_PWM, -BASE_PWM)
                pwmL, pwmR = BASE_PWM, -BASE_PWM
                
        elif state == "NAVIGATE_TO_GOAL":
            # Llegada al objetivo
            if dist_to_goal <= GOAL_TOLERANCE_MM:
                driver.active_brake()
                print(f"[GOAL] Waypoint {current_wp_idx+1} alcanzado: ({robot_x:.1f}, {robot_y:.1f})")
                current_wp_idx += 1
                state_timer_ms = now_ms
                state = "GOAL_REACHED"
                continue
                
            # Deteccion critica
            if dist_l < DIST_CRITICAL_MM or dist_r < DIST_CRITICAL_MM:
                driver.active_brake()
                state_timer_ms = now_ms
                state = "EMERGENCY_BRAKE"
            elif dist_l < DIST_BRAKE_MM or dist_r < DIST_BRAKE_MM:
                driver.active_brake()
                turn_left = (dist_l > dist_r)
                detour_angle = yaw + (70.0 if turn_left else -70.0)
                state_timer_ms = now_ms
                state = "AVOID_OBSTACLE"
            else:
                # Heading Hold PI
                h_err = normalize_angle(target_heading_deg - yaw)
                integral_error = clamp(integral_error + (h_err * 0.01), -INTEGRAL_MAX, INTEGRAL_MAX)
                correction = (KP * h_err) + (KI * integral_error)
                pwmL = int(clamp(BASE_PWM - correction, MIN_PWM, MAX_PWM))
                pwmR = int(clamp(BASE_PWM + correction, MIN_PWM, MAX_PWM))
                driver.set_speeds(pwmL, pwmR)
                
        elif state == "AVOID_OBSTACLE":
            err = normalize_angle(detour_angle - yaw)
            if abs(err) <= ANGLE_TOLERANCE_DEG or time.ticks_diff(now_ms, state_timer_ms) > 1500:
                driver.active_brake()
                state = "ORIENT_TO_GOAL"
            elif err > 0:
                driver.set_speeds(-BASE_PWM, BASE_PWM)
            else:
                driver.set_speeds(BASE_PWM, -BASE_PWM)
                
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
                turn_left = (dist_l > dist_r)
                detour_angle = yaw + (70.0 if turn_left else -70.0)
                state_timer_ms = now_ms
                state = "AVOID_OBSTACLE"
                
        elif state == "GOAL_REACHED":
            driver.active_brake()
            if time.ticks_diff(now_ms, state_timer_ms) >= 1000:
                state = "ORIENT_TO_GOAL"
                
        # -------------------------------------------------------------
        # C. Telemetria a 50 Hz
        # -------------------------------------------------------------
        if time.ticks_diff(now_ms, last_telem_ms) >= 20:
            last_telem_ms = now_ms
            print(f"$NAV,{now_ms},{state},{robot_x:.1f},{robot_y:.1f},{yaw:.1f},{dist_to_goal:.1f},{dist_l},{dist_r},{pwmL},{pwmR}")

    driver.active_brake()
    print("[MISSION] Trayectoria de puntos completada con exito.")

if __name__ == '__main__':
    main()
