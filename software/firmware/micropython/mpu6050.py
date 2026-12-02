"""
Driver MPU6050 para MicroPython (ESP32)
Lectura de velocidad angular Gyro Z a 100 Hz y calibracion de bias en reposo
"""
import time
import struct

class MPU6050:
    def __init__(self, i2c, addr=0x68):
        self.i2c = i2c
        self.addr = addr
        self.bias_z = 0.0
        
        # Despertar el sensor (PWR_MGMT_1 = 0)
        self.i2c.writeto_mem(self.addr, 0x6B, b'\x00')
        # Configurar giroscopo a +/- 500 deg/s (GYRO_CONFIG: FS_SEL = 1 -> 65.5 LSB/(deg/s))
        self.i2c.writeto_mem(self.addr, 0x1B, b'\x08')

    def read_gyro_z_raw(self):
        """Lee el registro GYRO_ZOUT (0x47 y 0x48)."""
        data = self.i2c.readfrom_mem(self.addr, 0x47, 2)
        raw_z = struct.unpack('>h', data)[0]
        return raw_z / 65.5

    def calibrate(self, duration_sec=2.0):
        """Calibra el sesgo (bias) durante 2 segundos en reposo a ~100 Hz."""
        samples = int(duration_sec * 100)
        total = 0.0
        for _ in range(samples):
            total += self.read_gyro_z_raw()
            time.sleep_ms(10)
        self.bias_z = total / samples
        return self.bias_z

    def get_gyro_z(self):
        """Retorna velocidad angular corregida en deg/s."""
        return self.read_gyro_z_raw() - self.bias_z
