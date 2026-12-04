package com.ajv.robotcontrol.ui.control

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.waitForUpOrCancellation
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import com.ajv.robotcontrol.data.model.DetectionDto
import com.ajv.robotcontrol.data.model.TelemetryDto
import com.ajv.robotcontrol.data.remote.LinkState
import com.ajv.robotcontrol.ui.components.StatusRail
import com.ajv.robotcontrol.ui.theme.RobotControlTheme
import com.ajv.robotcontrol.ui.theme.RobotPalette
import com.ajv.robotcontrol.ui.theme.RobotTextStyles

@Composable
fun ControlScreen(
    state: ControlUiState,
    onSetMode: (String) -> Unit,
    onManualPress: (linear: Double, angular: Double) -> Unit,
    onManualRelease: () -> Unit,
    onResetOrigin: () -> Unit,
    onClearObstacles: () -> Unit,
    onEStop: () -> Unit,
    modifier: Modifier = Modifier
) {
    DisposableEffect(Unit) {
        onDispose { onManualRelease() }
    }

    val tel = state.telemetry
    val isManualActive = tel.state == "MANUAL"
    val linkLabel = when (state.linkState) {
        LinkState.CONNECTED -> "OK"
        LinkState.CONNECTING -> "WAIT"
        LinkState.DISCONNECTED -> "OFF"
    }

    Column(
        modifier = modifier
            .fillMaxSize()
            .background(RobotPalette.PaperBg)
    ) {
        StatusRail(
            linkLabel = linkLabel,
            isLinkHealthy = state.linkState == LinkState.CONNECTED,
            modeLabel = tel.state,
            batteryPct = tel.battery.pct,
            batteryVolts = tel.battery.volts
        )

        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(12.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp)
        ) {
            Text(text = "02 TELEMANDO Y SUPERVISION", style = RobotTextStyles.SectionCode)

            // Mode & quick actions
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                ActionButton(
                    label = "MODO AUTONOMO",
                    active = tel.state == "AUTONOMO",
                    onClick = { onSetMode("AUTONOMO") },
                    modifier = Modifier.weight(1f)
                )
                ActionButton(
                    label = "MODO MANUAL",
                    active = isManualActive,
                    onClick = { onSetMode("MANUAL") },
                    modifier = Modifier.weight(1f)
                )
            }

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                ActionButton(
                    label = "SET_POSE (ORIGEN)",
                    active = false,
                    onClick = onResetOrigin,
                    modifier = Modifier.weight(1f)
                )
                ActionButton(
                    label = "CLEAR_OBSTACLES",
                    active = false,
                    onClick = onClearObstacles,
                    modifier = Modifier.weight(1f)
                )
            }

            // Dead-man D-pad (only sends MANUAL_VEL in MANUAL mode)
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .background(RobotPalette.PaperSurfaceAlt)
                    .border(1.dp, RobotPalette.InkPrimary)
                    .padding(10.dp),
                verticalArrangement = Arrangement.spacedBy(6.dp),
                horizontalAlignment = Alignment.CenterHorizontally
            ) {
                Text(
                    text = if (isManualActive) "PAD MANUAL ACTIVO (SOLTAR = FRENO)" else "ACTIVA MODO MANUAL PARA CONDUCIR",
                    style = RobotTextStyles.SectionCode
                )
                ManualPadButton(
                    label = "▲ AVANZAR",
                    enabled = isManualActive,
                    onPress = { onManualPress(0.65, 0.0) },
                    onRelease = onManualRelease,
                    modifier = Modifier.fillMaxWidth(0.5f)
                )
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    ManualPadButton(
                        label = "◀ IZQ",
                        enabled = isManualActive,
                        onPress = { onManualPress(0.0, 0.70) },
                        onRelease = onManualRelease,
                        modifier = Modifier.weight(1f)
                    )
                    ManualPadButton(
                        label = "■ STOP",
                        enabled = true,
                        onPress = onManualRelease,
                        onRelease = onManualRelease,
                        modifier = Modifier.weight(1f)
                    )
                    ManualPadButton(
                        label = "DER ▶",
                        enabled = isManualActive,
                        onPress = { onManualPress(0.0, -0.70) },
                        onRelease = onManualRelease,
                        modifier = Modifier.weight(1f)
                    )
                }
                ManualPadButton(
                    label = "▼ RETROCEDER",
                    enabled = isManualActive,
                    onPress = { onManualPress(-0.55, 0.0) },
                    onRelease = onManualRelease,
                    modifier = Modifier.fillMaxWidth(0.5f)
                )
            }

            // Vision detections box
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .border(1.dp, RobotPalette.InkPrimary)
                    .padding(8.dp),
                verticalArrangement = Arrangement.spacedBy(4.dp)
            ) {
                Text(text = "DETECCIONES VISION CSI-2", style = RobotTextStyles.SectionCode)
                if (tel.detections.isEmpty()) {
                    Text(text = "Sin objetos reportados", style = RobotTextStyles.TelemetryTabular)
                } else {
                    tel.detections.take(3).forEach { det ->
                        Text(
                            text = "${det.label.uppercase()} | ${(det.conf * 100).toInt()}% | ${"%.2f".format(det.distEstM)} m",
                            style = RobotTextStyles.TelemetryTabular
                        )
                    }
                }
            }

            // Event log
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .weight(1f)
                    .border(1.dp, RobotPalette.InkPrimary)
                    .padding(8.dp)
            ) {
                Text(text = "BITACORA DE EVENTOS", style = RobotTextStyles.SectionCode)
                HorizontalDivider(
                    modifier = Modifier.padding(vertical = 4.dp),
                    thickness = 1.dp,
                    color = RobotPalette.GridLine
                )
                LazyColumn(modifier = Modifier.fillMaxSize()) {
                    items(state.logs) { line ->
                        Text(
                            text = line,
                            style = RobotTextStyles.TelemetryTabular,
                            modifier = Modifier.padding(vertical = 2.dp)
                        )
                    }
                }
            }

            // Always-accessible E-STOP
            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .background(RobotPalette.AlertDanger)
                    .border(1.dp, RobotPalette.InkPrimary)
                    .clickable { onEStop() }
                    .padding(vertical = 10.dp),
                contentAlignment = Alignment.Center
            ) {
                Text(
                    text = "E-STOP / PARADA DE EMERGENCIA",
                    style = RobotTextStyles.PixelHeader.copy(color = RobotPalette.OnInkText)
                )
            }
        }
    }
}

@Composable
private fun ActionButton(
    label: String,
    active: Boolean,
    onClick: () -> Unit,
    modifier: Modifier = Modifier
) {
    Box(
        modifier = modifier
            .background(if (active) RobotPalette.InkPrimary else RobotPalette.PaperSurfaceAlt)
            .border(1.dp, RobotPalette.InkPrimary)
            .clickable { onClick() }
            .padding(vertical = 10.dp, horizontal = 6.dp),
        contentAlignment = Alignment.Center
    ) {
        Text(
            text = label,
            style = RobotTextStyles.LabelCaps.copy(
                color = if (active) RobotPalette.OnInkText else RobotPalette.InkPrimary
            ),
            maxLines = 1
        )
    }
}

@Composable
private fun ManualPadButton(
    label: String,
    enabled: Boolean,
    onPress: () -> Unit,
    onRelease: () -> Unit,
    modifier: Modifier = Modifier
) {
    Box(
        modifier = modifier
            .height(44.dp)
            .background(if (enabled) RobotPalette.PaperBg else RobotPalette.GridLine)
            .border(1.dp, RobotPalette.InkPrimary)
            .pointerInput(enabled) {
                if (!enabled) return@pointerInput
                awaitEachGesture {
                    awaitFirstDown(requireUnconsumed = false)
                    onPress()
                    waitForUpOrCancellation()
                    onRelease()
                }
            },
        contentAlignment = Alignment.Center
    ) {
        Text(
            text = label,
            style = RobotTextStyles.LabelCaps.copy(
                color = if (enabled) RobotPalette.InkPrimary else RobotPalette.InkSecondary
            )
        )
    }
}

@Preview(showBackground = true)
@Composable
fun ControlScreenPreview() {
    RobotControlTheme {
        ControlScreen(
            state = ControlUiState(
                linkState = LinkState.CONNECTED,
                telemetry = TelemetryDto(
                    state = "MANUAL",
                    detections = listOf(DetectionDto("person", 0.88, distEstM = 1.25))
                ),
                logs = listOf("[12:04:11] Modo -> MANUAL", "[12:04:01] Conectado a ws://192.168.4.1:8765")
            ),
            onSetMode = {},
            onManualPress = { _, _ -> },
            onManualRelease = {},
            onResetOrigin = {},
            onClearObstacles = {},
            onEStop = {}
        )
    }
}
