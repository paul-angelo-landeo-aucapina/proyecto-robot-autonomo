"""
Controlador Principal del Robot Sumo Autónomo en Salón de Clases (Raspberry Pi)
Integra:
  1. Visión Artificial (YOLO NCNN + Picamera2/OpenCV) -> Detecta zapatos y personas en el suelo.
  2. Sensores ToF (VL53L0X) -> Detecta patas de sillas/carpetas y evita colisiones.
  3. Máquina de Estados Finitos (FSM) + Control PWM de motores (L298N / TB6612FNG).
"""
import time
import cv2
import board
import RPi.GPIO as GPIO
from ultralytics import YOLO
from tof_sensors import ArraySensoresToF

# Intentar importar Picamera2 (nativo en Raspberry Pi OS Bookworm)
try:
    from picamera2 import Picamera2
    USA_PICAMERA2 = True
except ImportError:
    USA_PICAMERA2 = False

# --- CONFIGURACIÓN DE PINES MOTORES (BCM) ---
IN1, IN2, ENA = 5, 6, 12     # Motor Izquierdo
IN3, IN4, ENB = 13, 19, 18   # Motor Derecho

# --- PARÁMETROS DE NAVEGACIÓN Y SEGURIDAD ---
DIST_CRITICA_CM = 18.0       # Distancia mínima ToF ante pata de silla
DIST_PRECAUCION_CM = 35.0
UMBRAL_CONFIANZA = 0.50
MODELO_PATH = "runs_robot_sumo/detector_salon/weights/best_ncnn_model"

class ControlMotores:
    def __init__(self):
        GPIO.setmode(GPIO.BCM)
        GPIO.setwarnings(False)
        for pin in [IN1, IN2, ENA, IN3, IN4, ENB]:
            GPIO.setup(pin, GPIO.OUT)
        self.pwm_a = GPIO.PWM(ENA, 1000)
        self.pwm_b = GPIO.PWM(ENB, 1000)
        self.pwm_a.start(0)
        self.pwm_b.start(0)

    def mover(self, vel_izq, vel_der):
        """Velocidades entre -100 y 100."""
        # Motor Izquierdo
        GPIO.output(IN1, GPIO.HIGH if vel_izq >= 0 else GPIO.LOW)
        GPIO.output(IN2, GPIO.LOW if vel_izq >= 0 else GPIO.HIGH)
        self.pwm_a.ChangeDutyCycle(min(abs(vel_izq), 100))

        # Motor Derecho
        GPIO.output(IN3, GPIO.HIGH if vel_der >= 0 else GPIO.LOW)
        GPIO.output(IN4, GPIO.LOW if vel_der >= 0 else GPIO.HIGH)
        self.pwm_b.ChangeDutyCycle(min(abs(vel_der), 100))

    def detener(self):
        self.mover(0, 0)

    def limpiar(self):
        self.detener()
        GPIO.cleanup()

def inicializar_camara():
    if USA_PICAMERA2:
        picam2 = Picamera2()
        config = picam2.create_preview_configuration(main={"size": (320, 320), "format": "RGB888"})
        picam2.configure(config)
        picam2.start()
        return picam2
    else:
        cap = cv2.VideoCapture(0)
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 320)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 320)
        return cap

def obtener_frame(cam):
    if USA_PICAMERA2:
        return cam.capture_array()
    else:
        ret, frame = cam.read()
        return frame if ret else None

def main():
    print("[INFO] Cargando modelo YOLO...")
    model = YOLO(MODELO_PATH, task="detect")

    print("[INFO] Inicializando sensores ToF VL53L0X...")
    tof = ArraySensoresToF(
        pines_xshut=[board.D17, board.D27, board.D22],
        direcciones_i2c=[0x30, 0x31, 0x32]
    )

    motores = ControlMotores()
    cam = inicializar_camara()
    print("[INFO] Sistema activo. Iniciando bucle de control...")

    try:
        while True:
            # 1. Leer sensores ToF (Prioridad 1: Evasión de sillas/obstáculos físicos)
            dist = tof.leer_distancias_cm()

            # 2. Capturar imagen e inferir con YOLO (Prioridad 2: Zapatos y personas en suelo)
            frame = obtener_frame(cam)
            if frame is None:
                continue

            resultados = model.predict(frame, imgsz=320, conf=UMBRAL_CONFIANZA, verbose=False)
            persona_en_suelo = False
            zapato_cerca = False
            pos_x_objetivo = 0.5  # Normalizado [0, 1]

            for r in resultados:
                for box in r.boxes:
                    cls_id = int(box.cls[0])
                    nombre_clase = model.names[cls_id]
                    x1, y1, x2, y2 = box.xyxy[0].tolist()
                    area_relativa = ((x2 - x1) * (y2 - y1)) / (320 * 320)
                    centro_x = ((x1 + x2) / 2.0) / 320.0

                    if nombre_clase == "persona_suelo":
                        persona_en_suelo = True
                    elif nombre_clase == "zapato" and area_relativa > 0.12:
                        zapato_cerca = True
                        pos_x_objetivo = centro_x

            # 3. Máquina de Estados Finitos (Toma de Decisiones)
            if persona_en_suelo:
                # Detención total inmediata por seguridad si hay alguien sentado/caído en el suelo
                estado = "ALERTA_PERSONA_SUELO -> DETENIDO"
                motores.detener()

            elif dist["centro"] < DIST_CRITICA_CM or (dist["izquierda"] < DIST_CRITICA_CM and dist["derecha"] < DIST_CRITICA_CM):
                # Obstáculo frontal (pata de silla o carpeta) -> Retroceder y girar
                estado = "EVASION_SILLA_FRONTAL"
                motores.mover(-55, -55)
                time.sleep(0.25)
                motores.mover(60, -60)
                time.sleep(0.30)

            elif dist["izquierda"] < DIST_PRECAUCION_CM:
                estado = "EVASION_SILLA_IZQ -> GIRO_DER"
                motores.mover(65, 25)

            elif dist["derecha"] < DIST_PRECAUCION_CM:
                estado = "EVASION_SILLA_DER -> GIRO_IZQ"
                motores.mover(25, 65)

            elif zapato_cerca:
                # Evitar pisar o chocar contra zapatos de estudiantes
                estado = "EVASION_ZAPATO"
                if pos_x_objetivo < 0.5:
                    motores.mover(65, -45)  # Zapato a la izquierda -> girar derecha
                else:
                    motores.mover(-45, 65)  # Zapato a la derecha -> girar izquierda
                time.sleep(0.20)

            else:
                # Patrullaje / avance nominal en el salón
                estado = "EXPLORACION_NORMAL"
                motores.mover(55, 55)

            print(f"[{estado}] ToF(cm): I={dist['izquierda']} C={dist['centro']} D={dist['derecha']}")

    except KeyboardInterrupt:
        print("
[INFO] Apagando robot de forma segura...")
    finally:
        motores.limpiar()
        if USA_PICAMERA2:
            cam.stop()
        else:
            cam.release()

if __name__ == "__main__":
    main()
