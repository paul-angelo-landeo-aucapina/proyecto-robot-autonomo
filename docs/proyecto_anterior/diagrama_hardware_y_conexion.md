# Guía de Conexión y Arquitectura Hardware del Robot Móvil Autónomo

Este documento detalla las conexiones eléctricas, gestión de potencia y configuración de los componentes descritos en la especificación del proyecto.

---

## 1. Mapa Completo de Pines (Pinout Unificado)

| Componente | Pin del Componente | Pin ESP32 / ESP32-S3 | Función / Observación |
| :--- | :--- | :--- | :--- |
| **MPU6050** | VCC | 3.3V (o 5V si tiene reg.) | Alimentación lógica |
| | GND | GND | Masa común |
| | SCL | GPIO 22 | Bus I2C común (Fast Mode 400 kHz) |
| | SDA | GPIO 21 | Bus I2C común (Fast Mode 400 kHz) |
| | AD0 | GND | Fija dirección I2C en `0x68` |
| **VL53L0X Izquierdo** | VCC | 3.3V | Alimentación del sensor láser ToF |
| | GND | GND | Masa común |
| | SCL | GPIO 22 | Bus I2C compartido |
| | SDA | GPIO 21 | Bus I2C compartido |
| | XSHUT | **GPIO 18** | Pin de control de apagado / reasignación a `0x30` |
| **VL53L0X Derecho** | VCC | 3.3V | Alimentación del sensor láser ToF |
| | GND | GND | Masa común |
| | SCL | GPIO 22 | Bus I2C compartido |
| | SDA | GPIO 21 | Bus I2C compartido |
| | XSHUT | **GPIO 19** | Pin de control de apagado / reasignación a `0x31` |
| **Driver TB6612FNG** | VM | Batería +7.4V (Pack 2S) | Alimentación de potencia de motores |
| | VCC | 3.3V (ESP32) | Nivel lógico de control |
| | GND | GND | Masa común (unir masa de batería y ESP32) |
| | STBY | **GPIO 4** | Standby (HIGH = Activo, LOW = Desactivado) |
| | PWMA | **GPIO 27** | PWM Hardware LEDC Canal 0 @ 20 kHz (Motor Izq) |
| | AIN1 | **GPIO 25** | Sentido Motor Izquierdo |
| | AIN2 | **GPIO 26** | Sentido Motor Izquierdo |
| | PWMB | **GPIO 13** | PWM Hardware LEDC Canal 1 @ 20 kHz (Motor Der) |
| | BIN1 | **GPIO 14** | Sentido Motor Derecho |
| | BIN2 | **GPIO 12** | Sentido Motor Derecho |
| | AO1 / AO2 | Motor TT Izquierdo | Bornes del motorreductor 1:48 |
| | BO1 / BO2 | Motor TT Derecho | Bornes del motorreductor 1:48 |

---

## 2. Esquema de Alimentación y Regulación

```
[ Pack 2S Li-Ion 18650 (7.4V nom / 8.4V max) ]
               │
          [ Switch ON/OFF ]
               ├───► TB6612FNG (Pin VM)  [Añadir condensador 100uF entre VM y GND]
               │
          [ Módulo Buck Step-Down Mini MP1584EN / LM2596 ]
               │   (Ajustar potenciómetro a exactamente 5.0V antes de conectar)
               │
               ├───► ESP32 (Pin 5V / VIN)
               │         │
               │     (Regulador LDO 3.3V interno del ESP32)
               │         │
               │         └───► VCC de Sensores (MPU6050, VL53L0X x2, TB6612 VCC)
               │
          [ GND COMÚN ] ── Unir masa de batería, buck, ESP32 y TB6612
```

---

## 3. Resolución de Conflicto de Direcciones I2C (Sensores ToF)

Ambos sensores VL53L0X vienen de fábrica con la dirección fija `0x29`. Para operarlos en el mismo bus I2C sin multiplexor:
1. En el arranque, el ESP32 coloca `GPIO 18` y `GPIO 19` en `LOW` (ambos sensores se apagan).
2. Se activa únicamente el sensor izquierdo (`GPIO 18 = HIGH`).
3. Por software, se le envía el comando para cambiar su dirección I2C a `0x30`.
4. Luego se activa el sensor derecho (`GPIO 19 = HIGH`).
5. Se le reasigna la dirección `0x31` (o se deja en `0x29`).
6. Ambos sensores coexisten pacíficamente en el mismo bus I2C junto al MPU6050 (`0x68`).

---

## 4. Guía de Calibración y Sintonización del Controlador PI (Heading Hold)

Los motores TT tienen asimetrías de fricción y bobinado. El algoritmo compensa este error en tiempo real:
1. **Calibración inicial de 2 segundos**: El robot debe permanecer inmóvil al encenderse para calcular el sesgo $b_z$ del giróscopo ($\omega_z$).
2. **Sintonía de $K_p$**: Iniciar con $K_p = 2.5$. Si el robot serpentea o vibra hacia los lados, reducir $K_p$. Si desvía su trayectoria recta lentamente, incrementar $K_p$.
3. **Sintonía de $K_i$**: Iniciar con $K_i = 0.05$ a $0.08$. Corrige errores acumulados por una rueda más desgastada que la otra. El anti-windup clamp evita sobrepicos.
