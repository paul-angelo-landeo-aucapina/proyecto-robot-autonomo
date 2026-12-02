"""
Módulo de lectura para múltiples sensores ToF VL53L0X en Raspberry Pi (I2C)
Permite detectar patas de sillas, carpetas y obstáculos bajos alrededor del robot.
"""
import time
import board
import busio
import digitalio
import adafruit_vl53l0x

class ArraySensoresToF:
    def __init__(self, pines_xshut, direcciones_i2c):
        """
        Inicializa múltiples sensores VL53L0X asignando direcciones I2C únicas mediante pines XSHUT.
        :param pines_xshut: Lista de pines GPIO (board.D17, board.D27, board.D22)
        :param direcciones_i2c: Lista de direcciones nuevas (ej. [0x30, 0x31, 0x32])
        """
        self.i2c = busio.I2C(board.SCL, board.SDA)
        self.xshut_pins = []
        self.sensores = []

        # 1. Apagar todos los sensores poniendo XSHUT en LOW
        for pin in pines_xshut:
            gpio = digitalio.DigitalInOut(pin)
            gpio.direction = digitalio.Direction.OUTPUT
            gpio.value = False
            self.xshut_pins.append(gpio)
        time.sleep(0.05)

        # 2. Encender uno por uno y reasignar su dirección I2C
        for i, (gpio, addr) in enumerate(zip(self.xshut_pins, direcciones_i2c)):
            gpio.value = True
            time.sleep(0.05)
            sensor = adafruit_vl53l0x.VL53L0X(self.i2c)
            sensor.set_address(addr)
            # Configurar presupuesto de tiempo (ms) para balance velocidad/precisión
            sensor.measurement_timing_budget = 33000
            self.sensores.append(sensor)

    def leer_distancias_cm(self):
        """Retorna diccionario con distancias en centímetros [izq, centro, der]."""
        etiquetas = ["izquierda", "centro", "derecha"]
        lecturas = {}
        for etiqueta, sensor in zip(etiquetas, self.sensores):
            try:
                dist_mm = sensor.range
                # Filtrar lecturas fuera de rango (> 1200 mm)
                lecturas[etiqueta] = round(dist_mm / 10.0, 1) if dist_mm < 1200 else 120.0
            except Exception:
                lecturas[etiqueta] = 120.0
        return lecturas

if __name__ == "__main__":
    # Ejemplo de prueba independiente: 3 sensores (Izquierda, Centro, Derecha)
    pines = [board.D17, board.D27, board.D22]
    direcciones = [0x30, 0x31, 0x32]
    tof = ArraySensoresToF(pines, direcciones)

    print("Iniciando lectura de sensores ToF (Presiona Ctrl+C para salir)...")
    try:
        while True:
            dists = tof.leer_distancias_cm()
            print(f"Distancias (cm) -> Izq: {dists['izquierda']} | Centro: {dists['centro']} | Der: {dists['derecha']}")
            time.sleep(0.1)
    except KeyboardInterrupt:
        print("Lectura detenida.")
