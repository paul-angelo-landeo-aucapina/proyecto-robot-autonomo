"""
Driver VL53L0X completo para MicroPython en ESP32 / ESP32-S3
Incluye:
  - Control de encendido secuencial via XSHUT y reasignacion I2C (0x29 -> target_addr)
  - Secuencia real de inicializacion y calibracion (DataInit, StaticInit, VHV/Phase)
  - Modo continuo (back-to-back) y lectura no bloqueante de distancia en mm
"""
from machine import Pin
import time

# Registros clave VL53L0X
_REG_SYSRANGE_START = 0x00
_REG_SYSTEM_SEQUENCE_CONFIG = 0x01
_REG_SYSTEM_INTERRUPT_CONFIG_GPIO = 0x0A
_REG_SYSTEM_INTERRUPT_CLEAR = 0x0B
_REG_RESULT_INTERRUPT_STATUS = 0x13
_REG_RESULT_RANGE_MM = 0x1E
_REG_GPIO_HV_MUX_ACTIVE_HIGH = 0x84
_REG_I2C_SLAVE_DEVICE_ADDRESS = 0x8A
_REG_VHV_CONFIG_PAD_SCL_SDA = 0x89

# Configuracion de sintonizacion por defecto (ST API)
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


class VL53L0XSensor:
    def __init__(self, i2c, xshut_pin, target_addr=0x30):
        self.i2c = i2c
        self.xshut = Pin(xshut_pin, Pin.OUT)
        self.target_addr = target_addr
        self.addr = 0x29
        self.stop_variable = 0
        self.ready = False
        self.last_dist_mm = 2000

        # Apagar sensor inicialmente para evitar colision en 0x29
        self.xshut.value(0)

    def _w8(self, reg, val):
        self.i2c.writeto_mem(self.addr, reg, bytes([val & 0xFF]))

    def _r8(self, reg):
        return self.i2c.readfrom_mem(self.addr, reg, 1)[0]

    def _r16(self, reg):
        d = self.i2c.readfrom_mem(self.addr, reg, 2)
        return (d[0] << 8) | d[1]

    def _perform_single_ref_calibration(self, vhv_init_byte):
        self._w8(_REG_SYSRANGE_START, 0x01 | vhv_init_byte)
        t0 = time.ticks_ms()
        while (self._r8(_REG_RESULT_INTERRUPT_STATUS) & 0x07) == 0:
            if time.ticks_diff(time.ticks_ms(), t0) > 200:
                return False
            time.sleep_ms(2)
        self._w8(_REG_SYSTEM_INTERRUPT_CLEAR, 0x01)
        self._w8(_REG_SYSRANGE_START, 0x00)
        return True

    def power_on_and_init(self):
        """Enciende por XSHUT, inicializa registros VL53L0X, reasigna direccion e inicia continuo."""
        self.xshut.value(1)
        time.sleep_ms(15)
        self.addr = 0x29

        try:
            # 1. Reasignar direccion I2C antes de encender el siguiente sensor
            if self.target_addr != 0x29:
                self._w8(_REG_I2C_SLAVE_DEVICE_ADDRESS, self.target_addr & 0x7F)
                self.addr = self.target_addr
                time.sleep_ms(5)

            # 2. DataInit (modo 2.8V I/O + I2C estandar)
            self._w8(_REG_VHV_CONFIG_PAD_SCL_SDA, self._r8(_REG_VHV_CONFIG_PAD_SCL_SDA) | 0x01)
            self._w8(0x88, 0x00)
            self._w8(0x80, 0x01)
            self._w8(0xFF, 0x01)
            self._w8(0x00, 0x00)
            self.stop_variable = self._r8(0x91)
            self._w8(0x00, 0x01)
            self._w8(0xFF, 0x00)
            self._w8(0x80, 0x00)

            # 3. Cargar tuning settings
            for reg, val in _TUNING_SETTINGS:
                self._w8(reg, val)

            # 4. Configurar interrupcion de muestra lista (active low)
            self._w8(_REG_SYSTEM_INTERRUPT_CONFIG_GPIO, 0x04)
            self._w8(_REG_GPIO_HV_MUX_ACTIVE_HIGH, self._r8(_REG_GPIO_HV_MUX_ACTIVE_HIGH) & ~0x10)
            self._w8(_REG_SYSTEM_INTERRUPT_CLEAR, 0x01)

            # 5. Calibracion de referencia VHV y Phase
            self._w8(_REG_SYSTEM_SEQUENCE_CONFIG, 0x01)
            self._perform_single_ref_calibration(0x40)
            self._w8(_REG_SYSTEM_SEQUENCE_CONFIG, 0x02)
            self._perform_single_ref_calibration(0x00)
            self._w8(_REG_SYSTEM_SEQUENCE_CONFIG, 0xE8)

            # 6. Iniciar medicion continua back-to-back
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
        except Exception as exc:
            print(f"[ERROR] VL53L0X init fallo en addr 0x{self.target_addr:02X}: {exc}")
            self.ready = False
            return False

    def read_distance_mm(self):
        """Lectura no bloqueante de distancia en mm; retorna ultimo valor valido si aun mide."""
        if not self.ready:
            return 2000
        try:
            if (self._r8(_REG_RESULT_INTERRUPT_STATUS) & 0x07) != 0:
                dist = self._r16(_REG_RESULT_RANGE_MM)
                self._w8(_REG_SYSTEM_INTERRUPT_CLEAR, 0x01)
                self.last_dist_mm = dist if (20 <= dist < 8190) else 2000
        except Exception:
            pass
        return self.last_dist_mm
