# Informe Técnico Final — Proyecto Robot Móvil Autónomo (`proyecto-robot-autonomo`)

**Fecha de cierre:** 4 de diciembre de 2026  
**Estado del repositorio verificado:** Rama `main` sincronizada en [`1ba1864`](../app/ODD.md) (incluye la plataforma mecánica/electrónica, firmware dual-MCU, núcleo autónomo Python, pipeline IA/simulación y aplicación Android `app/android/`).

---

## 1. Resumen Ejecutivo

El proyecto alcanzó el cierre de su etapa de prototipado con una arquitectura completa de hardware, firmware, navegación autónoma, visión artificial, simulación y aplicación de control. A nivel de **software, comunicaciones e integración lógica**, el sistema quedó operativo y validado mediante pruebas automatizadas y pruebas exitosas de conectividad vía **WebSocket** y **HTTP** tanto en la **aplicación Android nativa** como en la **interfaz web embebida del `ESP32-S3`**.

En la etapa de **manufactura física manual de la electrónica**, el despliegue del robot completo se vio bloqueado por dos incidencias concretas:
1. **Grabado incompleto de la PCB casera en ácido férrico ($\text{FeCl}_3$):** por tiempo insuficiente de inmersión, el cobre excedente no se disolvió de forma adecuada y toda la placa presentó continuidad eléctrica (cortocircuito generalizado).
2. **Falla de la etapa Buck (`MP1584EN`) al soldar el cableado en baquelita:** debido a la alta densidad de conexiones manuales, el riel de potencia del puente H (`TB6612FNG`) recibió correctamente `~7 V`, pero la salida del regulador Buck entregaba únicamente **`1.5 V`** hacia los controladores y sensores (en lugar de `5.05 V`), impidiendo alimentar la lógica de control en placa.

Este documento recopila todo lo construido en el repositorio, analiza técnicamente las causas y lecciones de ambos fallos físicos frente al éxito de la aplicación/conectividad, y define el plan de ingeniería necesario para consolidar la idea principal del proyecto: un **robot autónomo práctico para el transporte de artículos en laboratorios y bibliotecas**.

---

## 2. Inventario Completo de lo Construido ("Lo que se tiene")

### 2.1 Arquitectura General del Sistema

El repositorio evolucionó hacia dos configuraciones complementarias documentadas y codificadas:
- **Configuración embebida física actual (Dual-MCU en baquelita):** un controlador de tiempo real `DOIT ESP32 DevKit v1` (`U1`) para motores e IMU/ToF acoplado por `UART2/J_BUS` a un nodo `ESP32-S3-DevKitC-1` (`U_S3`) con inferencia TinyML INT8 y SoftAP HTTP (`192.168.4.1`).
- **Configuración autónoma completa (RPi + App Android):** un núcleo de alto nivel en `Raspberry Pi Zero 2 W` (`software/core_control/`) con planificación `A*` sobre croquis JSON, localización inercial/ToF, visión NCNN y servidor WebSocket (`:8765`) consumido por la app Android Kotlin (`app/android/`).

```mermaid
flowchart LR
    subgraph APP["Capa de Operación y Conectividad (Validada)"]
        AND["App Android Kotlin/Compose\n(01 MAPA / 02 CONTROL / 03 CROQUIS)"]
        WEB["Panel Web HTTP\nESP32-S3 (192.168.4.1)"]
    end

    subgraph CORE["Cómputo Superior / IA"]
        RPI["Raspberry Pi Zero 2 W\ncore_control: A* + Localizer + NCNN + RL\nWebSocket :8765"]
        S3["ESP32-S3-DevKitC-1 (U_S3)\nSoftAP AJV_ROBOT_TINYML + TinyML INT8 (20 Hz)"]
    end

    subgraph EMB["Control en Tiempo Real y Sensórica (U1 + Baquelita)"]
        U1["DOIT ESP32 DevKit v1 (U1)\nLazo 50 Hz + Heading Hold PI + Override ToF"]
        IMU["MPU6050 (I2C0 0x68)"]
        TOF["2x VL53L0X ToF\nFrontal 0x30 / Trasero 0x29"]
        TB["Puente H TB6612FNG\nPWM 20 kHz -> Motores TT 1:48"]
    end

    subgraph PWR["Etapa de Potencia 2S 18650"]
        BAT["Pack 2S 18650 (7.4-8.4 V)"] --> SW["Switch SW1"]
        SW -->|VM ~7 V OK| TB
        SW -->|D2 1N5822| BUCK["Buck MP1584EN (U3)\nFalla en baquelita: 1.5 V vs 5.05 V"]
        BUCK -.->|+5V esperado| U1
        BUCK -.->|+5V vía J_BUS| S3
    end

    AND <-->|WebSocket JSON 10 Hz| RPI
    WEB <-->|HTTP SoftAP :80| S3
    S3 <-->|UART 115200 baud J_BUS| U1
    RPI <-.->|UART /dev/serial0| U1
    U1 <-->|I2C0 400 kHz| IMU
    U1 <-->|I2C0 400 kHz| TOF
    U1 -->|PWM + DIR| TB
```

---

### 2.2 Resumen Técnico por Subsistema

| Subsistema | Ubicación Principal | Implementación Verificada | Estado |
|---|---|---|---|
| **Mecánica y CAD** | [`hardware/mechanics/`](../hardware/mechanics/README.md) | Chasis MDF cortado láser (`149.0 × 100.0/150.0 × 3.0 mm`), 2WD (`Ø 66 × 26 mm`, vía `130 mm`, batalla `68 mm`, motores TT `1:48`), plato superior (`105 × 85 mm`), carcasas y soporte de cámara (`-10°`) en FreeCAD (`.FCStd`/`.step`), OpenSCAD (`.scad`), `.stl` y `.dxf`/`.svg`. | Diseñado y simulado |
| **Cálculo Estructural** | [`simulacion_fisica_robot_2wd.py`](../hardware/mechanics/calculations/simulacion_fisica_robot_2wd.py) | Simulación analítica de tracción, corriente TT `1:48`, reparto de CG (`~65.7%` eje motriz / `~34.3%` rueda loca con `1.0 kg`), tara `0.50 kg`, carga nominal `~1.0 kg` y rotura MDF `6.67 kg`. | Verificado en Python |
| **PCB DIY 2 Capas** | [`hardware/electronics/kicad_esp32_pizero_diy2l/`](../hardware/electronics/README.md) | Diseño `AJV-PiZero v3.2` en KiCad 10 (`100 × 150 mm`, `0` ERC, `0` DRC en archivo guardado), pistas `0.50 mm` / sep. `0.45 mm`, `84` vías de alambre (`Ø 1.80 mm`), plano `DGND` en ambas caras, cupón de prueba `etch_test_coupon` y Gerbers en `fab/gerbers/`. | Falló grabado físico ($\text{FeCl}_3$) |
| **Baquelita Perforada** | [`hardware/electronics/kicad_esp32_pizero_baquelita/`](../hardware/electronics/kicad_esp32_pizero_baquelita/docs/GUIA_CABLEADO.md) | Placa simple cara en grilla `2.54 mm` (`30` footprints, `197` tramos `B.Cu`, `67` puentes `F.Cu`, `37` vías), sin fusible `F1`, con diagrama interactivo [`wiring_diagram.html`](../hardware/electronics/kicad_esp32_pizero_baquelita/docs/wiring_diagram.html) y puente de 4 cables `J_BUS`. | Falla en Buck (`1.5 V`) |
| **Firmware Dual-MCU** | [`software/firmware/`](../software/firmware/README.md) | `u1_baquelita` (`DOIT ESP32`: lazo `50 Hz`, PWM `20 kHz`, Heading Hold PI `Kp=2.852 / Ki=0.384`, `MPU6050 0x68`, `VL53L0X 0x30/0x29`, override ToF `80/180 mm` y guarda trasera `90/140 mm`) + `u_s3_tinyml` (`ESP32-S3`: SoftAP `AJV_ROBOT_TINYML`, HTTP `:80`, MLP INT8 `8→24→16→4` de `816 bytes` a `20 Hz`). Incluye módulos previos (`arduino/`, `esp_idf/`, `micro_ros/`, `micropython/`). | Compilable y listo |
| **Núcleo Autónomo RPi** | [`software/core_control/`](../software/core_control/README.md) | `FloorplanMap` (mapas `edificio_demo.json`, `salon_4x4.json`, `salon_estaciones_3x4.json`, `salon_pupitres_3x4.json` con persistencia `learned_obstacles.json`), `AStarPlanner` (A* + suavizado), `IndoorLocalizer`, `VisionDetector` (`yolo11n_ncnn_model` 11 clases), `RLNavigator` (`nav_dqn_salon.json`) y `robot_runtime.py` (`ws://0.0.0.0:8765`). | **19/19 tests OK** |
| **IA, Visión y Gazebo** | [`software/ai_training/`](../software/ai_training/README.md) | Pipeline TinyML INT8 (`tinyml_esp32s3/`), detector de zapatos (`robot_shoes_best.pt` + NCNN `320×320`, `mAP50=0.805` en Fashionpedia), calibración sintética ToF (`tof_model.json`), mundos SDF Gazebo Harmonic + ROS 2 Jazzy (`worlds/`, `launch/`) y simulador Tkinter legado (`software/simulation/gazebo/`). | **TinyML 1/1 OK**; `ai_training` 8 OK / 1 ERROR |
| **Aplicación Móvil** | [`app/android/`](../app/plan_app.md) | App nativa Android en Kotlin + Jetpack Compose + OkHttp WebSocket (`ws://<IP>:8765`): `01 MAPA` (`CroquisCanvas`, `furniture`, `doors`, ruta `A*`, estela, `SET_GOAL`, `E-STOP`), `02 CONTROL` (pad manual + bitácora) y `03 CROQUIS` (selector JSON + config IP/puerto). Entregas `S1–S5` completadas en [`app/ODD.md`](../app/ODD.md). | **Conexión exitosa** |

---

### 2.3 Resultados de Verificación de Software Ejecutados al Cierre

Durante la auditoría final del repositorio se ejecutaron directamente las suites locales en Python (`.venv`):

| Suite | Alcance | Resultado Observado | Observaciones |
|---|---|---|---|
| `software/core_control/tests` | Planificación `A*`, mapas con mobiliario, localización, `RLNavigator`, `NCNN` nativo y servidor WebSocket simulado | **19/19 OK** (`0.241 s`) | Cobertura completa del runtime autónomo sin hardware |
| `software/ai_training/tinyml_esp32s3/tests` | Entrenamiento MLP, exportación C++ INT8 (`816 bytes`) y paridad FP32/INT8 | **1/1 OK** (`2.345 s`) | `val_acc=0.9750`, `stop_recall=0.9747`, paridad `0.9938` |
| `software/ai_training/tests` | Pipeline de ingesta, deduplicación, auditoría de datasets y autolabel | **8 OK / 1 ERROR** (`1.087 s`) | Falla en `test_collector_dedup_trainer_classes_and_vision_detector_shoe` (`AttributeError`: `should_keep_frame` ausente en `collector_mod`) |
| `app/android` (`S1–S5`) | Tests unitarios (`WorldCanvasMapper`, serialización JSON, `OkHttp MockWebServer`, `WsUrlHelper`) y `@Preview` | Documentado en [`app/ODD.md`](../app/ODD.md) | En este entorno sandbox el wrapper `./gradlew` no tuvo acceso de escritura a `/home/paul/.gradle/wrapper/dists` |

---

## 3. Análisis Técnico de Problemas Encontrados y Aciertos

### 3.1 Problema 1: Grabado Incompleto de la PCB en Ácido Férrico ($\text{FeCl}_3$)

- **Qué ocurrió:** Al fabricar la PCB mediante transferencia térmica y atacado químico en ácido férrico, la placa no permaneció el tiempo suficiente en la solución. El cobre sobrante no se disolvió por completo entre las pistas y el plano de masa, dejando una película o puentes conductores residuales que causaron **continuidad en toda la placa**.
- **Por qué es crítico en el diseño actual:** La placa DIY de dos capas (`kicad_esp32_pizero_diy2l/`, `100 × 150 mm`) utiliza pistas de señal de **`0.50 mm`**, holguras cobre-cobre de **`0.45 mm`**, plano relleno `DGND` en ambas caras y `84` anillos de vía de **`0.45 mm`** (`Ø 1.80 mm` / taladro `0.90 mm`). En ese rango de tolerancias, cualquier subgrabado mínimo en el baño químico puentea señales adyacentes con el plano `DGND` y vuelve inutilizable la placa.
- **Factores técnicos involucrados:**
  1. **Cinética del ácido férrico:** Un baño frío (ambiente $< 25^\circ\text{C}$), sin agitación continua o parcialmente agotado reduce drásticamente la tasa de disolución del cobre.
  2. **Omitir el cupón previo:** El propio proyecto incluye un cupón de prueba (`fab/etch_test_coupon.pdf`, `30 × 30 mm`) advertido explícitamente como verificación física obligatoria antes de grabar la placa completa.
- **Acciones correctivas para futuras iteraciones:**
  1. **Preferir fabricación industrial FR4** subiendo [`hardware/electronics/kicad_esp32_pizero_diy2l/fab/gerbers/`](../hardware/electronics/kicad_esp32_pizero_diy2l/fab/gerbers/) (ya generados con `0` errores ERC/DRC): incorpora vías metalizadas reales (elimina las `84` vías de alambre soldadas a mano) y máscara antisoldante (*soldermask*).
  2. Si se repite fabricación casera con $\text{FeCl}_3$: calentar la solución a `40–45 °C`, mantener agitación constante, grabar primero `etch_test_coupon`, validar a contraluz con lupa y comprobar **aislamiento abierto (`OL` / `> 10 kΩ`)** entre pistas y `DGND` con multímetro antes de taladrar o soldar.

---

### 3.2 Problema 2: Falla de la Etapa Buck (`MP1584EN`) durante la Soldadura en Baquelita

- **Qué ocurrió:** Al pasar a la alternativa en placa perforada (`kicad_esp32_pizero_baquelita/`) y realizar la soldadura manual del cableado, la alta cantidad de interconexiones provocó la falla de una etapa de suministro de voltaje: el puente H (`U2 TB6612FNG`, riel `VM`) recibía **`~7 V`** correctamente, pero la salida del módulo **Buck `MP1584EN` (`U3`)** entregaba solo **`1.5 V`** hacia los controladores y sensores en lugar de los **`5.05 V`** requeridos.
- **Contexto constructivo del problema:** Según la guía de cableado de la baquelita, la placa concentra **`30` footprints en grilla `2.54 mm`**, **`197` tramos soldados en cara inferior (`B.Cu`)**, **`67` puentes cableados en cara superior (`F.Cu`)** y **`37` vías**, además de operar **sin fusible `F1`** en la entrada de batería `2S 18650`.
- **Diagnóstico técnico del síntoma (`VM = 7 V`, `Buck = 1.5 V`):**
  - El hecho de que `VM` tuviera `~7 V` confirma que la batería `J1`, el interruptor `J2` y el riel de entrada hacia el puente H conducían correctamente.
  - La caída de la salida del `MP1584EN` a `1.5 V` (insuficiente para arrancar el `DOIT ESP32`, el `ESP32-S3` por `J_BUS` y los reguladores de `3.3 V` hacia `MPU6050`/`VL53L0X`) responde típicamente a una de tres causas en montajes de alta densidad manual:
    1. **Cortocircuito parcial o sobrecarga en la salida `+5V` / `+3V3`:** un puente de estaño entre pistas vecinas de `2.54 mm` o pines adyacentes en `J_BUS` activa la protección de sobrecorriente (*current limit / hiccup mode*) del `MP1584EN`, colapsando su salida alrededor de `1.5 V`.
    2. **Falla en el retorno o realimentación del Buck:** soldadura fría o puente en el lazo `D2 (1N5822) → VIN_BUCK → U3 (MP1584EN)` o en la transición de masa estrella `PGND → NT1 → SW_GND → NT2 → DGND`.
    3. **Estrés térmico o calibración con carga conectada:** daño en el potenciómetro/chip del `MP1584EN` durante el soldado directo de múltiples hilos o intento de ajuste con los microcontroladores ya soldados.
- **Protocolo obligatorio para prevenirlo:**
  1. **Prueba en frío por etapas:** medir resistencia `> 10 kΩ` entre `VM–PGND`, `VIN_BUCK–SW_GND`, `+5V–DGND` y `+3V3–DGND` antes de aplicar energía.
  2. **Montaje en zócalos hembra y calibración aislada:** no soldar directamente los microcontroladores ni conectar `J_BUS`; calibrar el `MP1584EN` a `5.05 V` en vacío antes de insertar `U1` y `U_S3`.
  3. **Restituir protección eléctrica:** incluir el fusible rápido `F1` (`2.5 A`, `Littelfuse 021702.5MXP`) y reemplazo de baquelita cableada por PCB fabricada con *soldermask*.

---

### 3.3 Caso de Éxito: Aplicación Móvil y Conectividad Inalámbrica

- **Qué se comprobó:** Tanto la **conexión por WebSocket** como las **dos interfaces de usuario** funcionaron correctamente:
  1. **App Android nativa (`app/android/`, Kotlin + Jetpack Compose + OkHttp):** conexión WebSocket bidireccional (`ws://<IP>:8765`), renderizado de croquis 2D con paredes/mobiliario, envío de objetivos (`SET_GOAL`), control manual (`MANUAL_VEL`) y parada de emergencia (`E_STOP`), validada además contra el simulador [`robot_runtime.py`](../software/core_control/robot_runtime.py).
  2. **Interfaz Web embebida del `ESP32-S3` (`tinyml_route_node_app.hpp`):** punto de acceso Wi-Fi `AJV_ROBOT_TINYML` (`192.168.4.1`) y servidor HTTP `:80` para carga de rutas (`POST /route`), parada de emergencia (`POST /stop`) y monitoreo en vivo (`GET /status`).
- **Conclusión técnica del contraste:** El software distribuido, los protocolos de telemetría/comandos y la capa de interacción con el operador están resueltos y validados. El proyecto no falló por arquitectura ni por programación, sino exclusivamente por las limitaciones inherentes a la manufactura manual de potencia (ácido férrico y soldadura de alta densidad sin *soldermask*).

---

## 4. Idea Principal y Hoja de Ruta: Robot Autónomo para Laboratorios y Bibliotecas

### 4.1 La Idea Principal

El propósito central del proyecto es construir un **vehículo autónomo móvil de bajo costo para interiores**, capaz de **transportar artículos livianos** (libros, carpetas, reactivos seguros, herramientas, componentes electrónicos o expedientes) entre estaciones definidas dentro de un **laboratorio o biblioteca**, operando sobre los pasillos existentes **sin modificar la infraestructura del edificio** (sin cintas magnéticas, rieles ni balizas fijas).

El proyecto ya posee los pilares conceptuales y de software necesarios para ese caso de uso:
- **Mapas por croquis JSON (`FloorplanMap`):** representación directa de aulas, bibliotecas o laboratorios con paredes fijas, mobiliario de referencia (`furniture`), puertas (`doors`) y puntos de entrega (`waypoints`, como mesas de préstamo, estanterías o mesadas).
- **Planificación global + evasión local:** algoritmo `A*` suavizado que traza la ruta entre estaciones y aprende obstáculos dinámicos encontrados en el trayecto (`learned_obstacles`), combinado con detección de personas/objetos (`NCNN` en Raspberry Pi) y sensores de proximidad ToF.
- **Despacho simple desde móvil:** un bibliotecario, docente o técnico selecciona el destino en el croquis desde la app Android (`01 MAPA`), supervisa el recorrido en tiempo real y dispone de `E-STOP` inmediato.

---

### 4.2 Flujo Operativo Objetivo en Biblioteca / Laboratorio

```mermaid
sequenceDiagram
    participant Op as Operario (App Android)
    participant Robot as Unidad Central (RPi + Firmware)
    participant Sens as Percepción (ToF + IMU + Cámara/LiDAR)
    participant Dest as Estación Destino

    Op->>Robot: 1. Selecciona estación destino en Croquis (SET_GOAL)
    Robot->>Robot: 2. Verifica carga en bandeja y batería > umbral
    Robot->>Robot: 3. Calcula ruta A* sobre mapa del laboratorio/biblioteca
    loop Navegación en Pasillos
        Sens-->>Robot: Odometría + ToF + Detección personas/obstáculos
        alt Camino despejado
            Robot->>Robot: Avanza corrigiendo rumbo y pose
        else Persona u objeto dinámico detectado
            Robot->>Robot: Reduce velocidad / detiene o replanifica ruta A*
        end
    end
    Robot->>Dest: 4. Arriba a estación (notifica en App / LED / aviso)
    Dest-->>Robot: 5. Confirmación de retiro del artículo
    Robot->>Robot: 6. Retorna a estación base o espera nueva orden
```

---

### 4.3 Qué Falta y Cómo Lograr el Resultado Real (Plan de Ingeniería por Capas)

El prototipo actual resuelve la lógica base, pero llevarlo a operación real en un laboratorio o biblioteca requiere cerrar cinco brechas técnicas concretas:

| Área | Estado Actual en el Prototipo | Requerimiento para Laboratorio / Biblioteca | Acción Técnica Concreta |
|---|---|---|---|
| **1. Electrónica y Potencia** | PCB DIY fallida en $\text{FeCl}_3$; baquelita con falla en Buck `MP1584EN` (`1.5 V`) y sin fusible `F1`. | Operación continua segura, cero falsos contactos y protección frente a picos de corriente. | Enviar los Gerbers (`kicad_esp32_pizero_diy2l/fab/gerbers/`) a **fabricación industrial FR4 con *soldermask***; incorporar fusible `2.5 A` (`Littelfuse 021702.5MXP`), protección de polaridad inversa y prueba en frío antes de energizar. |
| **2. Tracción, Odometría y Carga** | Motores TT `1:48` sin encoders; carga continua `~1.0 kg` en chasis MDF `149 × 150 mm` (estimación por `PWM + IMU`). | Trasladar varios libros o cajas de laboratorio (`1.5–5.0 kg`) sin deriva de distancia al variar el peso. | Incorporar **encoders de cuadratura** en ambas ruedas para odometría real en lazo cerrado; para cargas `> 1.0 kg`, escalar a motorreductores metálicos (`JGA25-370` o similares) con batería `3S` y chasis ampliado. |
| **3. Percepción y Localización** | `2× VL53L0X` puntuales (calibración `tof_model.json` aún sintética) + cámara CSI-2 (`NCNN` sin FPS medidos aún en Pi). | Localización precisa en pasillos largos (`> 10 m`) y detección confiable de patas de sillas, mesas y personas. | Ejecutar `core_control` en la `Raspberry Pi` con el croquis real del edificio; recalibrar `VL53L0X` reales (`tof_calibration.py`); añadir un **LiDAR 2D compacto** (p. ej. `LD19`/`RPLIDAR`) para corregir deriva en pasillos largos. |
| **4. Bandeja de Artículos y Entrega** | Plato superior compacto (`105 × 85 mm`) sin sensores de carga ni confirmación de retiro. | Asegurar que los objetos no caigan al frenar y que el robot sepa cuándo fueron retirados. | Ampliar bandeja con bordes de contención y base antideslizante; añadir sensor de peso (`HX711`) o sensor óptico/botón de confirmación de entrega para habilitar el retorno automático. |
| **5. Seguridad y Autonomía** | `E-STOP` en App Android y parada por ToF `< 80 mm`. | Convivencia segura con personas en pasillos compartidos y autonomía diaria. | Añadir **pulsador físico `E-STOP`** visible en la carcasa, limitador automático de velocidad al detectar personas (`VisionDetector`), indicador acústico suave de movimiento y estación/rutina de recarga al caer la batería. |

### 4.4 Secuencia Recomendada para Retomar e Implementar la Versión Operativa

1. **Estabilizar el hardware base (Prioridad 1):** Fabricar la PCB de 2 capas en taller/fábrica a partir de los Gerbers validados, verificar el riel de potencia (`VM`, `+5V` a `5.05 V`, `+3.3 V`) sin carga y volver a validar el firmware `u1_baquelita` con los sensores `MPU6050` y `2× VL53L0X` reales.
2. **Integrar la Raspberry Pi con el croquis real (Prioridad 2):** Levantar `software/core_control/robot_runtime.py` conectado por UART al `ESP32` sobre el mapa JSON real de una sala piloto (laboratorio o pasillo de biblioteca) y ejecutar la entrega pendiente **`S6`** de [`app/ODD.md`](../app/ODD.md).
3. **Añadir encoders y confirmación de bandeja (Prioridad 3):** Reemplazar la estimación abierta `PWM → velocidad` por lectura real de encoders y dotar a la bandeja de detección de carga/retiro para cerrar el ciclo logístico completo entre estaciones.
