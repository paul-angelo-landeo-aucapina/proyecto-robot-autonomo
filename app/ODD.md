# Guía de Ejecución ODD — Aplicación Android (`app/ODD.md`)

Este documento define el flujo **Organic Driven Development (ODD)** que debe seguir el agente de IA (y el desarrollador responsable) para construir la aplicación Android en Kotlin especificada en [`plan_app.md`](plan_app.md), respetando las directrices de [`.AGENTS.md`](.AGENTS.md).

---

## 1. Reglas Operativas del Ciclo ODD

1. **Lectura previa obligatoria:** Antes de crear o modificar código, leer completos [`plan_app.md`](plan_app.md), [`.AGENTS.md`](.AGENTS.md) y los esquemas de referencia [`../software/core_control/maps/edificio_demo.json`](../software/core_control/maps/edificio_demo.json), [`../software/core_control/maps/salon_estaciones_3x4.json`](../software/core_control/maps/salon_estaciones_3x4.json) y [`../software/core_control/maps/salon_pupitres_3x4.json`](../software/core_control/maps/salon_pupitres_3x4.json).
2. **Ejecución secuencial por entregas (`S1` → `S6`):** No avanzar a la siguiente entrega mientras la entrega actual tenga pruebas fallidas o pendientes.
3. **Política Test-First (`RED → GREEN → REFACTOR`):**
   - Para toda lógica pura (mapeo de coordenadas, parseo JSON, máquina de estados del repositorio, cliente WebSocket, validación de objetivos): escribir primero la prueba unitaria, observar el fallo inicial (`RED`), implementar el código mínimo limpio (`GREEN`) y refactorizar sin duplicación (`REFACTOR`).
   - Para componentes visuales Compose (`RobotPalette`, `StatusRail`, `BarcodeGauge`, `CroquisCanvas`): crear el `@Preview` con datos deterministas y verificar renderizado con la skill `compose-preview` o `./gradlew assembleDebug`.
4. **Cero declaraciones sin evidencia:** Nunca marcar una entrega como completada sin haber ejecutado las verificaciones tras la última edición de archivos.
5. **Actualización de bitácora:** Al completar cada entrega `S#`, actualizar la tabla de la Sección 3 cambiando `[ ]` a `[x]` y registrando el comando verificado.

---

## 2. Entregas Ordenadas (`S1` – `S6`)

### `S1` — Proyecto Base, Permisos y Sistema Visual Editorial/Pixel
- **Objetivo:** Crear la estructura Gradle en `app/android/`, configurar dependencias (`Jetpack Compose`, `OkHttp`, `kotlinx.serialization`), permisos de red local (`cleartext` para `ws://192.168.4.1:8765` y LAN) e implementar el tema visual sin estética genérica de IA.
- **Archivos objetivo:**
  - `app/android/build.gradle.kts`, `app/android/app/build.gradle.kts`
  - `app/android/app/src/main/AndroidManifest.xml`
  - `app/android/app/src/main/res/xml/network_security_config.xml`
  - `app/android/app/src/main/res/font/` (`silkscreen_*.ttf`, `space_grotesk_*.ttf`, `jetbrains_mono_*.ttf`)
  - `app/android/app/src/main/java/com/ajv/robotcontrol/ui/theme/{Color.kt, Type.kt, Theme.kt}`
  - `app/android/app/src/main/java/com/ajv/robotcontrol/ui/components/{StatusRail.kt, BarcodeGauge.kt}`
- **Riesgo:** `passive / low`
- **Criterios de aceptación:**
  - Sin permisos de micrófono (`RECORD_AUDIO`) ni dependencias de mapas GPS.
  - Paleta exacta (`#ECECE8`, `#111111`, `#B87333`, `#C93B2B`), elevación `0.dp`, bordes `1.dp`, fuentes pixel + tabular `tnum` cargadas.
  - Cero ilustraciones florales, cero gradientes neón, cero *glassmorphism*.
- **Verificación:** `./gradlew :app:assembleDebug` + render `@Preview` de `StatusRailPreview` y `BarcodeGaugePreview`.

---

### `S2` — DTOs JSON, Repositorio de Croquis y Geometría `WorldCanvasMapper`
- **Objetivo:** Implementar el contrato tipado exacto de los croquis (`walls`, `waypoints` y campos opcionales `furniture` y `doors`) y tramas WebSocket, más la matemática pura que transforma metros del edificio ↔ píxeles del lienzo (incluyendo `zoom`, `pan` e inversión del eje `Y` cartesiano).
- **Archivos objetivo:**
  - `app/android/app/src/main/assets/maps/edificio_demo.json` (copia exacta de `software/core_control/maps/edificio_demo.json`)
  - `app/android/app/src/main/assets/maps/salon_estaciones_3x4.json` (copia exacta de `software/core_control/maps/salon_estaciones_3x4.json`)
  - `app/android/app/src/main/assets/maps/salon_pupitres_3x4.json` (copia exacta de `software/core_control/maps/salon_pupitres_3x4.json`)
  - `app/android/app/src/main/java/com/ajv/robotcontrol/data/model/{FloorplanDto.kt, TelemetryDto.kt, CommandDto.kt}` (incluyendo `FurnitureDto` y `DoorDto` opcionales con defecto `emptyList()`)
  - `app/android/app/src/main/java/com/ajv/robotcontrol/data/repository/FloorplanRepository.kt`
  - `app/android/app/src/main/java/com/ajv/robotcontrol/domain/geometry/WorldCanvasMapper.kt`
  - `app/android/app/src/test/java/com/ajv/robotcontrol/WorldCanvasMapperTest.kt`
  - `app/android/app/src/test/java/com/ajv/robotcontrol/ProtocolSerializationTest.kt`
- **Riesgo:** `medium`
- **Test-First obligatorio:**
  1. Escribir primero `WorldCanvasMapperTest` (ida y vuelta `worldToCanvas` ↔ `canvasToWorld` con escala/pan, límites de paredes) y `ProtocolSerializationTest` (deserialización de trama `TELEMETRY` real y serialización de `SET_GOAL`, `SET_MODE`, `MANUAL_VEL`, `E_STOP`, `CLEAR_OBSTACLES`).
  2. Verificar que fallan antes de implementar (`RED`).
  3. Implementar DTOs y mapper (`GREEN`).
- **Verificación:** `./gradlew :app:testDebugUnitTest`.

---

### `S3` — Cliente WebSocket `OkHttp` y Estado Reactivo (`RobotRepository` + `StateFlow`)
- **Objetivo:** Conectar la app de forma persistente contra `ws://<RPI_IP>:8765`, manejar reconexión automática con *backoff* exponencial, *heartbeat* / estado de enlace (`CONNECTING`, `CONNECTED`, `DISCONNECTED`) y envío inmediato de comandos.
- **Archivos objetivo:**
  - `app/android/app/src/main/java/com/ajv/robotcontrol/data/remote/RobotWebSocketClient.kt`
  - `app/android/app/src/main/java/com/ajv/robotcontrol/data/repository/RobotRepository.kt`
  - `app/android/app/src/test/java/com/ajv/robotcontrol/RobotWebSocketClientTest.kt`
- **Riesgo:** `high` *(el enlace controla `E_STOP` y comandos de movimiento; requiere prueba determinista con `MockWebServer`)*.
- **Test-First obligatorio:**
  1. Escribir `RobotWebSocketClientTest` usando `okhttp3.mockwebserver.MockWebServer` probando: handshake, recepción de `TELEMETRY`, despacho prioritario de `{"cmd":"E_STOP"}` y reconexión tras caída del socket.
  2. Implementar cliente y repositorio sobre `StateFlow`.
- **Verificación:** `./gradlew :app:testDebugUnitTest` + prueba manual contra `python3 software/core_control/robot_runtime.py --sim --ws-port 8765`.

---

### `S4` — Pantalla `01 MAPA`: Croquis Interactivo, Coordenadas y `E-STOP`
- **Objetivo:** Construir la pantalla principal con riel superior de estado, lectura numérica grande en fuente pixel (`X`, `Y`, `θ`), lienzo `CroquisCanvas` interactivo, grilla inferior `1.dp` con ToF/detecciones y botón `E-STOP` fijo.
- **Archivos objetivo:**
  - `app/android/app/src/main/java/com/ajv/robotcontrol/ui/components/CroquisCanvas.kt`
  - `app/android/app/src/main/java/com/ajv/robotcontrol/ui/map/{MapScreen.kt, MapViewModel.kt, MapUiState.kt}`
- **Riesgo:** `high` *(seguridad operativa de `E-STOP` y precisión de coordenadas al tocar el croquis)*.
- **Criterios de aceptación:**
  - Dibuja paredes fijas (`#111111`), mobiliario de referencia opcional `furniture` (contorno discontinuo `#555552`, relleno `#E3E3DD`), puertas `doors`, grilla `0.5 m` (`#C8C8C0`), `waypoints`, obstáculos aprendidos en vivo (`learned_obstacles`), estela (`trail`), ruta `A*` (`#B87333`) y robot proporcional (`14.9 × 15.0 cm`) con flecha de orientación.
  - Toque en waypoint o punto libre muestra confirmación breve / envía `SET_GOAL`.
  - Gestos `pan` y `pinch zoom` sin bloquear el botón `E-STOP`.
- **Verificación:** `./gradlew :app:testDebugUnitTest` + `./gradlew :app:assembleDebug` + `compose-preview` de `MapScreenPreview`.

---

### `S5` — Pantallas `02 CONTROL` y `03 CROQUIS` + Navegación Inferior
- **Objetivo:** Implementar la vista de telemando manual + stream MJPEG opcional + bitácora de eventos (`02 CONTROL`) y la vista de carga de croquis JSON + configuración IP/puerto WebSocket (`03 CROQUIS`), conectadas mediante barra inferior plana de `1.dp`.
- **Archivos objetivo:**
  - `app/android/app/src/main/java/com/ajv/robotcontrol/ui/control/{ControlScreen.kt, ControlViewModel.kt}`
  - `app/android/app/src/main/java/com/ajv/robotcontrol/ui/floorplans/{FloorplansScreen.kt, FloorplansViewModel.kt}`
  - `app/android/app/src/main/java/com/ajv/robotcontrol/MainActivity.kt`
- **Riesgo:** `medium`
- **Criterios de aceptación:**
  - El pad manual solo emite `MANUAL_VEL` cuando el estado activo es `MANUAL` y envía velocidad cero al soltar el toque (*dead-man release*).
  - Botones explícitos para `MODO AUTONOMO`, `MODO MANUAL`, `SET_POSE (ORIGEN)` y `CLEAR_OBSTACLES`.
  - Permite importar un croquis `.json` mediante Storage Access Framework y cambiar IP/puerto WebSocket sin recompilar.
- **Verificación:** `./gradlew :app:testDebugUnitTest` + `./gradlew :app:assembleDebug` + `compose-preview`.

---

### `S6` — Verificación Integral End-to-End con Simulador RPi
- **Objetivo:** Validar el flujo completo de la app contra el simulador real del proyecto (`software/core_control/robot_runtime.py --sim`) en emulador o dispositivo Android, confirmando visualización de coordenadas, estela, obstáculos aprendidos y parada de emergencia.
- **Pasos:**
  1. Levantar simulador desde la raíz del repo:
     ```bash
     python3 software/core_control/robot_runtime.py --sim --ws-port 8765
     ```
  2. Conectar app Android (en emulador usar `ws://10.0.2.2:8765`, en dispositivo físico en la misma LAN usar `ws://<IP_LOCAL>:8765`).
  3. Verificar envío de `SET_GOAL` al tocar `P3 LABORATORIO`, movimiento de pose `(x, y, θ)` en tiempo real, renderizado de ruta/estela y respuesta inmediata de `E-STOP`.
  4. Inspeccionar capturas finales con `android screen` / `android layout` para confirmar fidelidad tipográfica y ausencia de solapamientos.

---

## 3. Bitácora de Progreso (Logbook)

| Entrega | Descripción | Estado | Evidencia / Comando Verificado |
| :--- | :--- | :---: | :--- |
| `S1` | Proyecto base, permisos LAN y tema editorial/pixel | `[x]` | `gradle :app:assembleDebug` (`app-debug.apk` generado) |
| `S2` | DTOs JSON, `FloorplanRepository` y `WorldCanvasMapper` | `[x]` | `gradle :app:testDebugUnitTest` (`WorldCanvasMapperTest`: 3/3, `ProtocolSerializationTest`: 4/4) |
| `S3` | Cliente WebSocket `OkHttp` + `MockWebServer` + `StateFlow` | `[x]` | `gradle :app:testDebugUnitTest` (`RobotWebSocketClientTest`: 1/1, `WsUrlHelperTest`: 2/2) |
| `S4` | Pantalla `01 MAPA` (`CroquisCanvas`, coordenadas, `E-STOP`) | `[x]` | `gradle :app:assembleDebug` + `@Preview` (`MapScreenPreview`, `CroquisCanvasPreview`) |
| `S5` | Pantallas `02 CONTROL`, `03 CROQUIS` y barra inferior | `[x]` | `gradle :app:assembleDebug` + `@Preview` (`ControlScreenPreview`, `FloorplansScreenPreview`) |
| `S6` | Prueba integral con `robot_runtime.py --sim` e inspección UI | `[ ]` | Pendiente de prueba integral con RPi/simulador completo |
