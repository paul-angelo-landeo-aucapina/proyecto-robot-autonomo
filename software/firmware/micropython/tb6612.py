"""
Driver TB6612FNG para MicroPython en ESP32
Control de motores TT con PWM por hardware a 20 kHz y Active Braking
"""
from machine import Pin, PWM

class TB6612MotorDriver:
    def __init__(self, stby=4, ain1=25, ain2=26, pwma=27, bin1=14, bin2=12, pwmb=13, freq=20000):
        self.stby = Pin(stby, Pin.OUT)
        self.ain1 = Pin(ain1, Pin.OUT)
        self.ain2 = Pin(ain2, Pin.OUT)
        self.pwma = PWM(Pin(pwma), freq=freq, duty=0)
        
        self.bin1 = Pin(bin1, Pin.OUT)
        self.bin2 = Pin(bin2, Pin.OUT)
        self.pwmb = PWM(Pin(pwmb), freq=freq, duty=0)
        
        # Habilitar driver
        self.stby.value(1)

    def active_brake(self):
        """Frenado electronico activo cortocircuitando terminales del motor."""
        self.ain1.value(1)
        self.ain2.value(1)
        self.pwma.duty(1023)
        
        self.bin1.value(1)
        self.bin2.value(1)
        self.pwmb.duty(1023)

    def coast(self):
        """Parada libre (sin torque de frenado)."""
        self.ain1.value(0)
        self.ain2.value(0)
        self.pwma.duty(0)
        
        self.bin1.value(0)
        self.bin2.value(0)
        self.pwmb.duty(0)

    def set_speeds(self, left_speed, right_speed):
        """
        Velocidades de -255 a +255.
        Convierte la escala 8-bit a 10-bit de MicroPython ESP32 (duty: 0-1023).
        """
        # Motor Izquierdo
        left_speed = max(-255, min(255, int(left_speed)))
        duty_l = int((abs(left_speed) / 255.0) * 1023)
        if left_speed >= 0:
            self.ain1.value(1)
            self.ain2.value(0)
        else:
            self.ain1.value(0)
            self.ain2.value(1)
        self.pwma.duty(duty_l)

        # Motor Derecho
        right_speed = max(-255, min(255, int(right_speed)))
        duty_r = int((abs(right_speed) / 255.0) * 1023)
        if right_speed >= 0:
            self.bin1.value(1)
            self.bin2.value(0)
        else:
            self.bin1.value(0)
            self.bin2.value(1)
        self.pwmb.duty(duty_r)
