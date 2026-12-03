# Plan de Desarrollo de la Aplicación Android (`app/plan_app.md`)

**Proyecto:** Robot Móvil Autónomo 2WD (`AJV-PiZero v3.x` — `DOIT ESP32` + `Raspberry Pi Zero 2 W`)  
**Objetivo del documento:** Especificación técnica y de diseño UI/UX para que el integrante responsable implemente la aplicación móvil nativa en **Kotlin** con **Jetpack Compose**, conectada al robot por **WebSocket** sobre Wi-Fi local.

---

## 1. Alcance Funcional de la App

La aplicación es la consola de monitoreo, localización en interiores y envío de objetivos para un robot diferencial (`14.9 × 15.0 cm`) equipado con cámara CSI-2, IMU `MPU6050` y sensores ToF `VL53L0X` frontal/trasero. **No incluye comandos de voz ni gestión de audio**, por decisión de arquitectura del equipo; la interacción es 100% táctil y visual.

### Requisitos obligatorios
1. **Coordenadas en tiempo real `(x, y, θ)`:** Mostrar la posición métrica estimada del robot dentro del edificio y su ángulo de orientación (`heading` en grados).
2. **Croquis / Plano del edificio con paredes definidas:** Renderizar un mapa 2D con las paredes fijas del edificio (cargadas desde un archivo JSON de croquis), escala métrica, grilla de referencia y puntos de interés nombrados (`waypoints`).
3. **Visualización de recorrido y obstáculos aprendidos:** Dibujar la estela histórica (`trail`) recorrida por el robot, la ruta planificada (`A*`) hacia el objetivo actual y los obstáculos dinámicos detectados y aprendidos en el camino.
4. **Selección de destino:** Permitir tocar un punto nombrado o cualquier coordenada libre válida dentro del croquis para enviar el objetivo (`SET_GOAL`), además de cancelar o ejecutar parada de emergencia (`E_STOP`).
5. **Supervisión de visión y telemetría:** Mostrar detecciones de personas/objetos reportadas por la Raspberry Pi Zero 2 W (opcionalmente con vista previa MJPEG en pestaña secundaria), distancias ToF frontal/trasera en `mm`, estado de batería Li-Ion 2S (`6.40 V – 8.40 V`) y estado de la máquina (`ESPERA`, `AUTONOMO`, `MANUAL`, `EVADIENDO`, `EMERGENCIA`).

---

## 2. Stack Tecnológico y Herramientas (Kotlin Nativo)

| Capa | Tecnología Recomendada | Propósito |
| :--- | :--- | :--- |
| **Lenguaje** | **Kotlin 2.x** + Coroutines / `StateFlow` | Concurrencia segura para telemetría continua (`10–20 Hz`) y estado reactivo. |
| **UI Toolkit** | **Jetpack Compose** (BOM estable reciente) | UI declarativa + `Canvas` nativo de alto rendimiento para el croquis 2D. |
| **Tema Base** | **Material 3** (completamente sobreescrito) | Solo como soporte de accesibilidad, ripples mínimos y controles base; sin look por defecto. |
| **Red WebSocket** | **OkHttp 4.x (`WebSocketListener`)** | Conexión bidireccional persistente con reconexión exponencial y *ping/pong*. |
| **Stream de Cámara (opcional)** | **OkHttp / Coil** o lector de frames `multipart/x-mixed-replace` (MJPEG) | Vista en vivo de baja latencia (`320×240`) desde la RPi Zero 2 W en la vista de telemetría. |
| **Serialización** | **kotlinx.serialization (`json`)** | Parseo estricto de tramas JSON y archivos de croquis sin reflexión pesada. |
| **Arquitectura** | **MVVM + UDF** (*Unidirectional Data Flow*) | `RobotUiState` inmutable, `RobotViewModel`, `RobotSocketRepository`. |
| **Build & Tooling** | **Android Studio** + **Gradle (Kotlin DSL)** + **`android` CLI** | Compilación, emuladores, `@Preview` renderizado y verificación de layouts. |
| **SDK Target** | `minSdk = 26` (Android 8.0), `targetSdk = 35`, `compileSdk = 35` | Compatibilidad amplia con teléfonos actuales y APIs modernas de red/permisos. |

### Permisos requeridos en `AndroidManifest.xml`
```xml
<uses-permission android:name="android.permission.INTERNET" />
<uses-permission android:name="android.permission.ACCESS_NETWORK_STATE" />
<uses-permission android:name="android.permission.ACCESS_WIFI_STATE" />
```
> **Nota de red local:** Como el servidor de la Raspberry Pi Zero 2 W usa `ws://` (texto plano en red local sin TLS público), se debe habilitar `android:usesCleartextTraffic="true"` o definir un `network_security_config.xml` permitiendo tráfico cleartext hacia `192.168.4.1` y subred LAN local (`192.168.x.x`).

---

## 3. Sistema de Diseño Visual (Sencillo, Ordenado y Sin Estilos "IA")

El diseño sigue una línea **Editorial Suiza + Instrumentación Pixel-Técnica**, inspirada en la composición tipográfica y grilla de la referencia visual del equipo (**excluyendo por completo cualquier ilustración botánica o flor**).

### 3.1 Reglas Anti-Estética Genérica ("Cero Estilo IA")
Queda explícitamente descartado el uso de:
- Gradientes neón (morado, azul eléctrico, cian) y fondos oscuros con resplandores (*glow*).
- *Glassmorphism* (desenfoques translúcidos) o tarjetas flotantes con sombras difusas (`elevation > 0.dp`).
- Bordes excesivamente redondeados (`24.dp+`) tipo burbuja en paneles de datos.
- Animaciones decorativas continuas, anillos pulsantes artificiales o saturación de emojis/íconos.

En su lugar, toda la interfaz se construye con **superficies planas mate**, **divisores rectos de `1.dp`**, **tipografía jerárquica nítida** y **espacio en blanco ordenado**.

### 3.2 Paleta de Colores (`Color.kt`)
```kotlin
object RobotPalette {
    val PaperBg          = Color(0xFFECECE8) // Fondo principal papel mate cálido
    val PaperSurfaceAlt  = Color(0xFFE3E3DD) // Fondo secundario para celdas / croquis
    val InkPrimary       = Color(0xFF111111) // Tinta negra: texto, paredes, bordes 1.dp, píldoras
    val InkSecondary     = Color(0xFF555552) // Etiquetas técnicas, cotas, grilla
    val GridLine         = Color(0xFFC8C8C0) // Líneas suaves de retícula métrica (0.5 m)
    val AccentCopper     = Color(0xFFB87333) // Único acento funcional: ruta A*, objetivo, vector robot
    val AlertDanger      = Color(0xFFC93B2B) // Reservado exclusivamente para E-STOP y ToF < 80 mm
    val OnInkText        = Color(0xFFECECE8) // Texto claro dentro de píldoras negras
}
```

### 3.3 Tipografías (`Type.kt` + `res/font/`)
Basadas directamente en la lámina tipográfica de referencia:
1. **Display Pixel-Bitmap (títulos principales y lectura numérica grande de coordenadas):**
   - Fuente recomendada: **`Silkscreen`** (Regular/Bold) o **`Pixelify Sans`** (Google Fonts, archivos `.ttf` en `app/src/main/res/font/`).
   - Uso: título de cabecera (`NAV / ROVER`), lectura principal `X: 2.40  Y: 1.85`, estado de máquina (`AUTONOMO`).
2. **Display Técnico Secundario (subtítulos y códigos de módulo):**
   - Fuente recomendada: **`VT323`** o **`Space Mono`** con espaciado amplio (`letterSpacing = 1.8.sp`, mayúsculas).
   - Uso: subtítulos de sección (`01 CROQUIS DE PLANTA`, `02 TELEMETRIA`, `03 PLANO`).
3. **Editorial Sans & Monospace Tabular (etiquetas, listas, métricas):**
   - Etiquetas y cuerpo: **`Space Grotesk`** o **`Inter`** en mayúsculas compactas (`11.sp – 13.sp`, peso Medium/SemiBold).
   - Valores numéricos vivos (ToF `mm`, ángulo `°`, batería `%`, FPS): **`JetBrains Mono`** con `fontFeatureSettings = "tnum"` para evitar saltos horizontales cuando cambian los dígitos.

### 3.4 Motivos Estructurales Permitidos (sin la flor)
- **Rieles superior e inferior de estado:** Barra horizontal delimitada por línea `1.dp`, con cápsulas/píldoras sólidas negras (`#111111`, radio `50%` solo en píldoras compactas de estado) alternadas con micro-etiquetas técnicas en mayúsculas: `[ WS: OK ]`, `[ MODO: AUTONOMO ]`, `[ BAT: 86% ]`.
- **Índices numéricos editoriales:** Marcadores `01`, `02`, `03` en tipografía monospace pequeña en la esquina superior izquierda de cada bloque funcional.
- **Retícula técnica y esquineros en el croquis:** Marcas de mira (`+`) en intersecciones de escala y esquineros finos (`┌ ┐ └ ┘`) en el marco del mapa, sin rellenos decorativos.
- **Tira tipo código de barras funcional:** Indicador lineal compacto monocromático en la cabecera/pie que representa visualmente la proximidad del ToF frontal y trasero mediante barras de ancho variable.

---

## 4. Arquitectura de Pantallas y Navegación

La app se organiza en **3 pantallas simples** accesibles desde una barra inferior plana con pestañas de texto (`01 MAPA`, `02 CONTROL`, `03 CROQUIS`) separada por un borde superior de `1.dp`:

### Pantalla `01 MAPA` (Principal — 100% enfocada en navegación)
- **Cabecera (Riel técnico):** Píldoras de estado (`LINK`, `MODO`, `BAT %`) + lectura grande en fuente pixel de coordenadas actuales `X / Y / θ`.
- **Lienzo Central (`~60%` de altura): Croquis Interactivo (`Compose Canvas`):**
  - **Paredes fijas del edificio:** Líneas sólidas `#111111` (`2.5.dp – 3.dp`).
  - **Mobiliario de referencia (`furniture`, opcional):** Contornos rectangulares discontinuos finos (`1.dp`, `#555552` o `#C8C8C0`) con relleno sutil `#E3E3DD` (sin bloquear la vista ni confundirse con paredes), etiquetados en `Space Grotesk` (`P1`, `MESA CENTRAL`, `C1..C4`, `MESA DOCENTE`) para ubicar dónde deberían estar las mesas mientras el robot descubre obstáculos reales en vivo.
  - **Puertas (`doors`, opcional):** Marca de apertura con arco fino `1.dp` (`#555552`) en el vano correspondiente.
  - **Grilla métrica (`0.5 m`):** Líneas finas `#C8C8C0` (`0.75.dp`).
  - **Puntos nombrados (`waypoints`):** Cuadrados huecos con etiqueta (`A1 RECEPCION`, `B2 PASILLO`).
  - **Obstáculos aprendidos:** Celdas o círculos con trama pixelada/rayada en `#111111` semitransparente o `#C93B2B` según confianza.
  - **Estela de recorrido (`trail`):** Trazo discontinuo fino `#555552` con los últimos `N` metros recorridos.
  - **Ruta planificada (`A*`):** Línea sólida `#B87333` hasta el objetivo seleccionado.
  - **Robot:** Silueta rectangular proporcional al chasis (`14.9 × 15.0 cm`) + flecha frontal de orientación `θ`.
  - **Gestos:** `detectTransformGestures` (pan + pinch zoom) y `detectTapGestures` para tocar un waypoint o punto libre y confirmar envío (`SET_GOAL`).
- **Panel Inferior en Grilla `1.dp`:**
  - Celda izquierda: Destino actual, distancia restante y última detección visual (`PERSONA 1.4m` / `DESPEJADO`).
  - Celda derecha: Lecturas ToF `F: 420 mm | T: 980 mm` y barra de proximidad.
  - Botón ancho rectangular de borde `1.dp` para **`E-STOP`** (fondo `#C93B2B`, texto `#ECECE8`, respuesta inmediata).

### Pantalla `02 CONTROL` (Telemando, Visión en Vivo y Bitácora)
- **Visor de cámara CSI-2 (`320×240`):** Recuadro rectangular `1.dp` con stream MJPEG opcional y superposición limpia de *bounding boxes* + etiqueta de clase detectada.
- **Control manual:** Cruceta direccional discreta o pad XY plano con grilla (sin efectos neón) que envía velocidades lineales/angulares únicamente en modo `MANUAL`.
- **Acciones rápidas:** Botones `MODO AUTONOMO`, `MODO MANUAL`, `RECALIBRAR ORIGEN (0,0)` y `LIMPIAR OBSTACULOS APRENDIDOS`.
- **Bitácora compacta:** Lista tabular de eventos recientes (`[12:04:11] Obstáculo aprendido en (1.80, 0.95)`).

### Pantalla `03 CROQUIS` (Selección y Gestión de Planos)
- Selector de archivo JSON de croquis incluido en `assets/maps/` o importado por `Storage Access Framework` (`ActivityResultContracts.OpenDocument`).
- Lista editable de puntos nombrados (`waypoints`) con botón `IR AQUI`.
- Configuración de conexión: IP/puerto WebSocket (`ws://192.168.4.1:8765` por defecto en AP o IP LAN configurable).

---

## 5. Estructura de Proyecto Kotlin Recomendada

```text
app/android/
├── app/
│   ├── build.gradle.kts
│   └── src/main/
│       ├── AndroidManifest.xml
│       ├── assets/
│       │   └── maps/
│       │       ├── edificio_demo.json
│       │       ├── salon_estaciones_3x4.json
│       │       └── salon_pupitres_3x4.json
│       ├── res/
│       │   ├── font/                  # silkscreen_*.ttf, space_grotesk_*.ttf, jetbrains_mono_*.ttf
│       │   └── xml/network_security_config.xml
│       └── java/com/ajv/robotcontrol/
│           ├── MainActivity.kt
│           ├── data/
│           │   ├── model/             # TelemetryDto, CommandDto, FloorplanDto
│           │   ├── remote/            # RobotWebSocketClient.kt (OkHttp)
│           │   └── repository/        # RobotRepository.kt, FloorplanRepository.kt
│           ├── domain/
│           │   └── geometry/          # WorldCanvasMapper.kt (metros <-> px)
│           └── ui/
│               ├── theme/             # Color.kt, Type.kt, Theme.kt
│               ├── components/        # StatusRail.kt, BarcodeGauge.kt, CroquisCanvas.kt
│               ├── map/               # MapScreen.kt, MapViewModel.kt
│               ├── control/           # ControlScreen.kt, ControlViewModel.kt
│               └── floorplans/        # FloorplansScreen.kt
```

---

## 6. Contrato de Datos (WebSocket + Croquis JSON)

### 6.1 Formato de Croquis del Edificio (`edificio_demo.json`, `salon_estaciones_3x4.json`, `salon_pupitres_3x4.json`)
Coordenadas en **metros** respecto a un origen `(0.0, 0.0)` conocido del piso. Los campos `doors` y `furniture` son opcionales (valor por defecto `[]`) y funcionan como referencia visual en el lienzo sin pre-bloquear el interior en `FloorplanMap` (el robot descubre obstáculos en el camino):
```json
{
  "map_id": "salon_estaciones_3x4",
  "name": "Salon 3x4m - Estaciones P1-P5 y Mesa Central",
  "resolution_m": 0.05,
  "bounds_m": { "width": 3.0, "height": 4.0 },
  "origin": { "x": 2.45, "y": 0.50, "theta_deg": 90.0 },
  "walls": [
    { "x1": 0.0, "y1": 0.0, "x2": 3.0, "y2": 0.0 },
    { "x1": 3.0, "y1": 0.0, "x2": 3.0, "y2": 4.0 },
    { "x1": 3.0, "y1": 4.0, "x2": 0.0, "y2": 4.0 },
    { "x1": 0.0, "y1": 4.0, "x2": 0.0, "y2": 0.0 }
  ],
  "doors": [
    { "id": "PUERTA", "x1": 2.15, "y1": 0.0, "x2": 2.85, "y2": 0.0, "swing_dir": "in" }
  ],
  "furniture": [
    { "id": "P1", "label": "P1", "x": 0.05, "y": 3.20, "width": 0.40, "height": 0.65, "kind": "desk" },
    { "id": "MESA_CENTRAL", "label": "MESA CENTRAL", "x": 1.00, "y": 1.35, "width": 0.60, "height": 1.60, "kind": "table" }
  ],
  "waypoints": [
    { "id": "WP_PUERTA", "label": "PUERTA", "x": 2.45, "y": 0.50 },
    { "id": "WP_P1", "label": "P1", "x": 0.72, "y": 3.52 },
    { "id": "WP_CENTRAL", "label": "MESA CENTRAL", "x": 1.88, "y": 2.15 }
  ]
}
```

### 6.2 Mensajes WebSocket (`ws://<RPI_IP>:8765`)

**Downlink (Robot → App, ~10 Hz):**
```json
{
  "type": "TELEMETRY",
  "ts_ms": 1732980000123,
  "state": "AUTONOMO",
  "pose": { "x": 2.45, "y": 1.82, "theta_deg": 42.5 },
  "goal": { "x": 8.50, "y": 4.00, "label": "LABORATORIO" },
  "path": [[2.45, 1.82], [3.50, 6.50], [8.50, 4.00]],
  "tof": { "front_mm": 640, "rear_mm": 1420 },
  "battery": { "volts": 7.82, "pct": 71 },
  "detections": [
    { "label": "person", "conf": 0.84, "bbox": [110, 40, 205, 215], "dist_est_m": 1.35 }
  ],
  "learned_obstacles": [
    { "x": 3.10, "y": 3.40, "radius_m": 0.18, "hits": 5 }
  ]
}
```

**Uplink (App → Robot):**
- Enviar objetivo desde el croquis:
  `{"cmd": "SET_GOAL", "x": 8.50, "y": 4.00, "label": "LABORATORIO"}`
- Cancelar objetivo / pasar a espera:
  `{"cmd": "CANCEL_GOAL"}`
- Cambiar modo (`AUTONOMO` / `MANUAL` / `ESPERA`):
  `{"cmd": "SET_MODE", "mode": "MANUAL"}`
- Control manual (solo válido en modo `MANUAL`, velocidades normalizadas `-1.0 .. 1.0`):
  `{"cmd": "MANUAL_VEL", "linear": 0.45, "angular": -0.30}`
- Parada de emergencia inmediata:
  `{"cmd": "E_STOP"}`
- Resetear origen o limpiar obstáculos aprendidos:
  `{"cmd": "SET_POSE", "x": 1.0, "y": 1.0, "theta_deg": 0.0}` / `{"cmd": "CLEAR_OBSTACLES"}`

---

## 7. Skills de UI/UX y Android Recomendadas para el Integrante

El desarrollador (o su agente asistente) puede apoyarse en estas *skills* específicas para acelerar diseño, maquetado Compose y validación visual sin perder limpieza:

### 7.1 Skills instaladas en el entorno (`android-cli-plugin` / Antigravity)
1. **`android-cli`** (`/home/paul/.gemini/config/plugins/android-cli-plugin/skills/SKILL.md`):
   - Crear la plantilla inicial del proyecto con `android create empty-activity --name="RobotNav" --output=./app/android`.
   - Consultar documentación oficial actualizada (`android docs compose canvas`, `android docs stateflow`).
   - Inspeccionar árbol UI y capturas reales en emulador o teléfono (`android layout`, `android screen`).
2. **`compose-preview`** (`/home/paul/.gemini/config/plugins/android-cli-plugin/skills/compose-preview/SKILL.md`):
   - Renderizar rápidamente funciones `@Preview` de Jetpack Compose (`CroquisCanvasPreview`, `StatusRailPreview`, `MapScreenPreview`) para validar tipografía pixel, grilla `1.dp` y proporciones antes de desplegar en hardware.
3. **`android-device-hub`** (`/home/paul/.gemini/config/plugins/android-cli-plugin/skills/device-hub/SKILL.md`):
   - Gestionar AVDs/emuladores y visualizar en vivo la app mientras se prueban eventos simulados de WebSocket.
4. **Skills Mobbin de diseño (`search` y `redesign-screen`)**:
   - Útiles si se desea consultar referencias reales de layouts minimalistas de telemetría o mapas limpios (manteniendo siempre la paleta papel + tinta negra y tipografía definida en la Sección 3).

### 7.2 Skills oficiales instalables vía `android skills`
Desde terminal con la CLI instalada, el integrante puede descubrir e instalar guías oficiales de Android/Compose ejecutando:
```bash
android skills list
android skills search compose
android skills search architecture
android skills search accessibility
```
Y complementar con guías oficiales de:
- **Jetpack Compose Graphics & Canvas** (transformaciones matriciales, `drawLine`, `drawPath`, `TextMeasurer` para etiquetas sobre el croquis).
- **Android Architecture & StateFlow** (`viewModelScope`, `SharingStarted.WhileSubscribed(5_000)` para ahorrar batería al minimizar la app).
- **Material 3 Custom Design Systems** (cómo anular `MaterialTheme` con tokens propios sin heredar estilos redondeados/coloreados por defecto).

---

## 8. Plan de Ejecución Sugerido (Hitos para el Integrante)

1. **Hito 1 — Esqueleto y Tema Tipográfico:** Crear proyecto Compose (`android create`), importar fuentes `.ttf` (`Silkscreen`, `Space Grotesk`, `JetBrains Mono`) y validar `@Preview` de `StatusRail`, `BarcodeGauge` y paleta `RobotPalette`.
2. **Hito 2 — Visor de Croquis (`CroquisCanvas`):** Cargar `edificio_demo.json`, implementar zoom/pan, dibujar paredes, grilla métrica, robot simulado y toque para fijar objetivo `(x, y)`.
3. **Hito 3 — Cliente WebSocket OkHttp:** Conectar contra el servidor Python de pruebas (mock o RPi real), actualizar `StateFlow` a `10–20 Hz` y validar reconexión automática al perder Wi-Fi.
4. **Hito 4 — Pantalla Control y Visor MJPEG:** Integrar pad manual, botón `E-STOP` siempre accesible y stream de cámara con cajas de detección.
5. **Hito 5 — Pruebas Integrales en Campo:** Verificar latencia, legibilidad bajo luz interior, precisión visual de la estela y respuesta inmediata de parada de emergencia.
