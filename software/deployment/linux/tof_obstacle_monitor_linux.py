#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Monitor y clasificador de obstaculos ToF (VL53L0X) en entorno Linux.
Soporta dos fuentes reales:
  - Modo 'serial': lee telemetria $TELEM o TEL: desde ESP32 (/dev/ttyUSB0, /dev/serial0)
  - Modo 'i2c':    lee 2x VL53L0X directamente en /dev/i2c-1 usando XSHUT
"""

import argparse
import time
from dataclasses import dataclass

DIST_CRITICAL_MM = 80
DIST_BRAKE_MM = 180


@dataclass
class ObstacleStatus:
    dist_left_mm: int
    dist_right_mm: int
    zone: str
    suggested_action: str


def evaluate_tof_obstacles(dist_left_mm: int, dist_right_mm: int) -> ObstacleStatus:
    min_d = min(dist_left_mm, dist_right_mm)
    if min_d < DIST_CRITICAL_MM:
        return ObstacleStatus(dist_left_mm, dist_right_mm, "CRITICO (<80mm)", "FRENADO_ACTIVO_Y_RETROCESO")
    if min_d < DIST_BRAKE_MM:
        action = "GIRAR_IZQUIERDA" if dist_left_mm > dist_right_mm else "GIRAR_DERECHA"
        return ObstacleStatus(dist_left_mm, dist_right_mm, "OBSTACULO (<180mm)", action)
    return ObstacleStatus(dist_left_mm, dist_right_mm, "LIBRE", "AVANCE_PERMITIDO")


def run_serial_monitor(port: str, baud: int) -> None:
    import serial

    print(f"[ToF LINUX] Escuchando telemetria ESP32 en {port} @ {baud} bps...")
    with serial.Serial(port, baud, timeout=0.1) as ser:
        while True:
            raw = ser.readline().decode("ascii", errors="ignore").strip()
            if not raw:
                continue
            dl, dr = None, None
            if raw.startswith("$TELEM,"):
                parts = raw.split(",")
                if len(parts) >= 7:
                    dl, dr = int(float(parts[5])), int(float(parts[6]))
            elif raw.startswith("TEL:"):
                parts = raw[4:].split(",")
                if len(parts) >= 2:
                    dl, dr = int(float(parts[0])), int(float(parts[1]))
            if dl is not None and dr is not None:
                st = evaluate_tof_obstacles(dl, dr)
                print(f"[ToF] L={st.dist_left_mm:4d}mm | R={st.dist_right_mm:4d}mm | {st.zone:<18s} | {st.suggested_action}")


def run_i2c_monitor(bus_num: int, xshut_left: int, xshut_right: int) -> None:
    from smbus2 import SMBus
    from vl53l0x_linux_i2c import LinuxVL53L0X

    bus = SMBus(bus_num)
    tof_l = LinuxVL53L0X(bus_num=bus_num, target_addr=0x30, xshut_gpio=xshut_left, bus=bus)
    tof_r = LinuxVL53L0X(bus_num=bus_num, target_addr=0x29, xshut_gpio=xshut_right, bus=bus)
    tof_l.shutdown()
    tof_r.shutdown()
    time.sleep(0.02)
    tof_l.init_continuous()
    tof_r.init_continuous()
    print(f"[ToF LINUX] 2x VL53L0X inicializados en /dev/i2c-{bus_num} (0x30 y 0x29)")

    try:
        while True:
            st = evaluate_tof_obstacles(tof_l.read_distance_mm(), tof_r.read_distance_mm())
            print(f"[ToF I2C] L={st.dist_left_mm:4d}mm | R={st.dist_right_mm:4d}mm | {st.zone:<18s} | {st.suggested_action}")
            time.sleep(0.05)
    finally:
        tof_l.close()
        tof_r.close()
        bus.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Monitor de obstaculos ToF VL53L0X en Linux")
    parser.add_argument("--mode", choices=["serial", "i2c"], default="serial", help="Fuente ToF: serial ESP32 o I2C Linux")
    parser.add_argument("--port", default="/dev/ttyUSB0", help="Puerto serie ESP32 (/dev/ttyUSB0, /dev/ttyACM0, /dev/serial0)")
    parser.add_argument("--baud", type=int, default=115200, help="Baudrate serial")
    parser.add_argument("--i2c-bus", type=int, default=1, help="Numero de bus /dev/i2c-<N>")
    parser.add_argument("--xshut-left", type=int, default=17, help="GPIO BCM XSHUT izquierdo (Linux SBC)")
    parser.add_argument("--xshut-right", type=int, default=27, help="GPIO BCM XSHUT derecho (Linux SBC)")
    parser.add_argument("--dry-run", action="store_true", help="Verificar logica de umbrales sin hardware")
    args = parser.parse_args()

    if args.dry_run:
        for dl, dr in ((600, 550), (160, 420), (65, 220)):
            st = evaluate_tof_obstacles(dl, dr)
            print(f"[DRY-RUN] L={st.dist_left_mm}mm R={st.dist_right_mm}mm -> {st.zone} ({st.suggested_action})")
        return

    try:
        if args.mode == "serial":
            run_serial_monitor(args.port, args.baud)
        else:
            run_i2c_monitor(args.i2c_bus, args.xshut_left, args.xshut_right)
    except KeyboardInterrupt:
        print("\n[ToF LINUX] Monitor detenido.")


if __name__ == "__main__":
    main()
