#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Driver nativo VL53L0X (ToF) para Linux SBC (/dev/i2c-1) usando smbus2.
Permite detectar obstaculos directamente desde Raspberry Pi / Jetson / Linux embebido
con soporte opcional de pines XSHUT (gpiozero) para multiples sensores en el mismo bus I2C.
"""

from __future__ import annotations

import time
from typing import Optional

try:
    from smbus2 import SMBus
except ImportError:
    SMBus = None  # type: ignore

_REG_SYSRANGE_START = 0x00
_REG_SYSTEM_SEQUENCE_CONFIG = 0x01
_REG_SYSTEM_INTERRUPT_CONFIG_GPIO = 0x0A
_REG_SYSTEM_INTERRUPT_CLEAR = 0x0B
_REG_RESULT_INTERRUPT_STATUS = 0x13
_REG_RESULT_RANGE_MM = 0x1E
_REG_GPIO_HV_MUX_ACTIVE_HIGH = 0x84
_REG_VHV_CONFIG_PAD_SCL_SDA = 0x89
_REG_I2C_SLAVE_DEVICE_ADDRESS = 0x8A

_TUNING_SETTINGS = (
    (0xFF, 0x01), (0x00, 0x00), (0xFF, 0x00), (0x09, 0x00), (0x10, 0x00),
    (0x11, 0x00), (0x24, 0x01), (0x25, 0xFF), (0x75, 0x00), (0xFF, 0x01),
    (0x4E, 0x2C), (0x48, 0x00), (0x30, 0x20), (0xFF, 0x00), (0x30, 0x09),
    (0x54, 0x00), (0x31, 0x04), (0x32, 0x03), (0x40, 0x83), (0x46, 0x25),
    (0x60, 0x00), (0x27, 0x00), (0x50, 0x06), (0x51, 0x00), (0x52, 0x96),
    (0x56, 0x08), (0x57, 0x30), (0x61, 0x00), (0x62, 0x00), (0x64, 0x00),
    (0x65, 0x00), (0x66, 0xA0), (0xFF, 0x01), (0x22, 0x32), (0x47, 0x14),
    (0x49, 0xFF), (0x4A, 0x00), (0xFF, 0x00), (0x7A, 0x0A), (0x7B, 0x00),
    (0x78, 0x21), (0xFF, 0x01), (0x23, 0x34), (0x42, 0x00), (0x44, 0xFF),
    (0x45, 0x26), (0x46, 0x05), (0x40, 0x40), (0x0E, 0x06), (0x20, 0x1A),
    (0x43, 0x40), (0xFF, 0x00), (0x34, 0x03), (0x35, 0x44), (0xFF, 0x01),
    (0x31, 0x04), (0x4B, 0x09), (0x4C, 0x05), (0x4D, 0x04), (0xFF, 0x00),
    (0x44, 0x00), (0x45, 0x20), (0x47, 0x08), (0x48, 0x28), (0x67, 0x00),
    (0x70, 0x04), (0x71, 0x01), (0x72, 0xFE), (0x76, 0x00), (0x77, 0x00),
    (0xFF, 0x01), (0x0D, 0x01), (0xFF, 0x00), (0x80, 0x01), (0x01, 0xF8),
    (0xFF, 0x01), (0x8E, 0x01), (0x00, 0x01), (0xFF, 0x00), (0x80, 0x00),
)


class LinuxVL53L0X:
    """Sensor ToF VL53L0X sobre /dev/i2c-<bus> en Linux."""

    def __init__(
        self,
        bus_num: int = 1,
        target_addr: int = 0x29,
        xshut_gpio: Optional[int] = None,
        bus: Optional["SMBus"] = None,
    ) -> None:
        if SMBus is None:
            raise RuntimeError("Falta smbus2. Instala en Linux con: pip install smbus2")

        self._owns_bus = bus is None
        self.bus = bus if bus is not None else SMBus(bus_num)
        self.target_addr = target_addr
        self.addr = 0x29
        self.stop_variable = 0
        self.ready = False
        self.last_dist_mm = 2000
        self._xshut_dev = None

        if xshut_gpio is not None:
            try:
                from gpiozero import OutputDevice

                self._xshut_dev = OutputDevice(xshut_gpio, initial_value=False)
            except Exception as exc:
                raise RuntimeError(
                    f"No se pudo controlar GPIO XSHUT {xshut_gpio} en Linux ({exc}). Instala gpiozero."
                ) from exc

    def shutdown(self) -> None:
        if self._xshut_dev is not None:
            self._xshut_dev.off()

    def _w8(self, reg: int, val: int) -> None:
        self.bus.write_byte_data(self.addr, reg, val & 0xFF)

    def _r8(self, reg: int) -> int:
        return int(self.bus.read_byte_data(self.addr, reg))

    def _r16(self, reg: int) -> int:
        data = self.bus.read_i2c_block_data(self.addr, reg, 2)
        return (int(data[0]) << 8) | int(data[1])

    def _single_ref_cal(self, vhv_init_byte: int) -> bool:
        self._w8(_REG_SYSRANGE_START, 0x01 | vhv_init_byte)
        t0 = time.monotonic()
        while (self._r8(_REG_RESULT_INTERRUPT_STATUS) & 0x07) == 0:
            if (time.monotonic() - t0) > 0.25:
                return False
            time.sleep(0.002)
        self._w8(_REG_SYSTEM_INTERRUPT_CLEAR, 0x01)
        self._w8(_REG_SYSRANGE_START, 0x00)
        return True

    def init_continuous(self) -> bool:
        """Enciende por XSHUT (si aplica), reasigna direccion I2C e inicia medicion continua."""
        if self._xshut_dev is not None:
            self._xshut_dev.on()
            time.sleep(0.015)

        self.addr = 0x29
        if self.target_addr != 0x29:
            self._w8(_REG_I2C_SLAVE_DEVICE_ADDRESS, self.target_addr & 0x7F)
            self.addr = self.target_addr
            time.sleep(0.005)

        self._w8(_REG_VHV_CONFIG_PAD_SCL_SDA, self._r8(_REG_VHV_CONFIG_PAD_SCL_SDA) | 0x01)
        self._w8(0x88, 0x00)
        self._w8(0x80, 0x01)
        self._w8(0xFF, 0x01)
        self._w8(0x00, 0x00)
        self.stop_variable = self._r8(0x91)
        self._w8(0x00, 0x01)
        self._w8(0xFF, 0x00)
        self._w8(0x80, 0x00)

        for reg, val in _TUNING_SETTINGS:
            self._w8(reg, val)

        self._w8(_REG_SYSTEM_INTERRUPT_CONFIG_GPIO, 0x04)
        self._w8(_REG_GPIO_HV_MUX_ACTIVE_HIGH, self._r8(_REG_GPIO_HV_MUX_ACTIVE_HIGH) & ~0x10)
        self._w8(_REG_SYSTEM_INTERRUPT_CLEAR, 0x01)

        self._w8(_REG_SYSTEM_SEQUENCE_CONFIG, 0x01)
        self._single_ref_cal(0x40)
        self._w8(_REG_SYSTEM_SEQUENCE_CONFIG, 0x02)
        self._single_ref_cal(0x00)
        self._w8(_REG_SYSTEM_SEQUENCE_CONFIG, 0xE8)

        self._w8(0x80, 0x01)
        self._w8(0xFF, 0x01)
        self._w8(0x00, 0x00)
        self._w8(0x91, self.stop_variable)
        self._w8(0x00, 0x01)
        self._w8(0xFF, 0x00)
        self._w8(0x80, 0x00)
        self._w8(_REG_SYSRANGE_START, 0x02)

        self.ready = True
        return True

    def read_distance_mm(self) -> int:
        """Lectura no bloqueante en milimetros; retorna 2000 mm si esta fuera de rango."""
        if not self.ready:
            return 2000
        try:
            if (self._r8(_REG_RESULT_INTERRUPT_STATUS) & 0x07) != 0:
                dist = self._r16(_REG_RESULT_RANGE_MM)
                self._w8(_REG_SYSTEM_INTERRUPT_CLEAR, 0x01)
                self.last_dist_mm = dist if (20 <= dist < 8190) else 2000
        except OSError:
            pass
        return self.last_dist_mm

    def close(self) -> None:
        if self._owns_bus and self.bus is not None:
            self.bus.close()
        if self._xshut_dev is not None:
            self._xshut_dev.close()
