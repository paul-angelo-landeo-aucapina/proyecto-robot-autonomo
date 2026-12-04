package com.ajv.robotcontrol.ui.map

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Text
import androidx.compose.material3.VerticalDivider
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import com.ajv.robotcontrol.data.model.BatteryDto
import com.ajv.robotcontrol.data.model.BoundsDto
import com.ajv.robotcontrol.data.model.DetectionDto
import com.ajv.robotcontrol.data.model.FloorplanDto
import com.ajv.robotcontrol.data.model.GoalDto
import com.ajv.robotcontrol.data.model.PoseDto
import com.ajv.robotcontrol.data.model.TelemetryDto
import com.ajv.robotcontrol.data.model.TofDto
import com.ajv.robotcontrol.data.model.WallSegmentDto
import com.ajv.robotcontrol.data.model.WaypointDto
import com.ajv.robotcontrol.data.remote.LinkState
import com.ajv.robotcontrol.data.remote.WsUrlHelper
import com.ajv.robotcontrol.ui.components.BarcodeGauge
import com.ajv.robotcontrol.ui.components.CroquisCanvas
import com.ajv.robotcontrol.ui.components.StatusRail
import com.ajv.robotcontrol.ui.theme.RobotControlTheme
import com.ajv.robotcontrol.ui.theme.RobotPalette
import com.ajv.robotcontrol.ui.theme.RobotTextStyles
import kotlin.math.hypot

@Composable
fun MapScreen(
    state: MapUiState,
    onMapTap: (x: Double, y: Double, label: String) -> Unit,
    onCancelGoal: () -> Unit,
    onEStop: () -> Unit,
    onConnectUrl: (String) -> Unit = {},
    onClearHistory: () -> Unit = {},
    modifier: Modifier = Modifier
) {
    val tel = state.telemetry
    val linkLabel = when (state.linkState) {
        LinkState.CONNECTED -> "OK"
        LinkState.CONNECTING -> "WAIT"
        LinkState.DISCONNECTED -> "OFF"
    }

    var showIpDialog by remember { mutableStateOf(false) }
    var showHistoryDialog by remember { mutableStateOf(false) }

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
            batteryVolts = tel.battery.volts,
            onLinkClick = { showIpDialog = true }
        )

        // Compact pixel coordinates block + quick IP / History buttons
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 10.dp, vertical = 4.dp),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Column {
                Text(text = "01 CROQUIS DE PLANTA", style = RobotTextStyles.SectionCode)
                Text(
                    text = "X:${"%.2f".format(tel.pose.x)} Y:${"%.2f".format(tel.pose.y)} ${"%.0f".format(tel.pose.thetaDeg)}°",
                    style = RobotTextStyles.PixelCoordinate.copy(fontSize = 16.sp)
                )
            }
            Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                MiniTagButton(label = "IP", onClick = { showIpDialog = true })
                MiniTagButton(
                    label = "HIST(${state.trailHistory.size})",
                    onClick = { showHistoryDialog = true }
                )
            }
        }

        // Interactive 2D floorplan
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .weight(1f)
                .padding(horizontal = 10.dp)
        ) {
            state.floorplan?.let { fp ->
                CroquisCanvas(
                    floorplan = fp,
                    telemetry = tel,
                    trailHistory = state.trailHistory,
                    onMapTap = onMapTap,
                    modifier = Modifier.fillMaxSize()
                )
            }
        }

        // Compact 1.dp Telemetry grid + E-STOP
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 10.dp, vertical = 6.dp),
            verticalArrangement = Arrangement.spacedBy(6.dp)
        ) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .height(IntrinsicSize.Min)
                    .border(1.dp, RobotPalette.InkPrimary)
            ) {
                Column(
                    modifier = Modifier
                        .weight(1f)
                        .padding(6.dp),
                    verticalArrangement = Arrangement.spacedBy(2.dp)
                ) {
                    val activeGoal = tel.goal
                    val goalText = activeGoal?.let { g ->
                        val dist = hypot(g.x - tel.pose.x, g.y - tel.pose.y)
                        "${g.label} (${"%.2f".format(dist)}m)"
                    } ?: state.pendingGoalLabel?.let { "$it (ENV.)" } ?: "TOCA EL MAPA"
                    Text(text = "DEST: $goalText", style = RobotTextStyles.LabelCaps, maxLines = 1)
                    val detText = tel.detections.firstOrNull()?.let { d ->
                        "${d.label.uppercase()} ${"%.1f".format(d.distEstM)}m"
                    } ?: "DESPEJADO | ${"%.2f".format(state.totalDistanceM)}m"
                    Text(text = detText, style = RobotTextStyles.TelemetryTabular, maxLines = 1)

                    if (activeGoal != null || state.pendingGoalLabel != null) {
                        Text(
                            text = "[ CANCELAR OBJETIVO ]",
                            style = RobotTextStyles.SectionCode.copy(color = RobotPalette.AccentCopper),
                            modifier = Modifier.clickable { onCancelGoal() }
                        )
                    }
                }

                VerticalDivider(modifier = Modifier.fillMaxHeight(), thickness = 1.dp, color = RobotPalette.InkPrimary)

                Box(
                    modifier = Modifier
                        .weight(0.95f)
                        .padding(4.dp)
                ) {
                    BarcodeGauge(
                        frontMm = tel.tof.frontMm,
                        rearMm = tel.tof.rearMm
                    )
                }
            }

            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .background(RobotPalette.AlertDanger)
                    .border(1.dp, RobotPalette.InkPrimary)
                    .clickable { onEStop() }
                    .padding(vertical = 9.dp),
                contentAlignment = Alignment.Center
            ) {
                Text(
                    text = "E-STOP / PARADA DE EMERGENCIA",
                    style = RobotTextStyles.PixelHeader.copy(
                        color = RobotPalette.OnInkText,
                        fontSize = 14.sp
                    )
                )
            }
        }
    }

    if (showIpDialog) {
        IpConfigDialog(
            currentUrl = state.wsUrl,
            onDismiss = { showIpDialog = false },
            onConnect = { url ->
                onConnectUrl(url)
                showIpDialog = false
            }
        )
    }

    if (showHistoryDialog) {
        TrailHistoryDialog(
            trail = state.trailHistory,
            totalDistanceM = state.totalDistanceM,
            onClear = onClearHistory,
            onDismiss = { showHistoryDialog = false }
        )
    }
}

@Composable
private fun MiniTagButton(label: String, onClick: () -> Unit) {
    Box(
        modifier = Modifier
            .background(RobotPalette.PaperSurfaceAlt)
            .border(1.dp, RobotPalette.InkPrimary)
            .clickable { onClick() }
            .padding(horizontal = 7.dp, vertical = 4.dp)
    ) {
        Text(text = label, style = RobotTextStyles.SectionCode.copy(color = RobotPalette.InkPrimary))
    }
}

@Composable
private fun IpConfigDialog(
    currentUrl: String,
    onDismiss: () -> Unit,
    onConnect: (String) -> Unit
) {
    val (initialHost, initialPort) = remember(currentUrl) { WsUrlHelper.parseHostAndPort(currentUrl) }
    var ip by remember { mutableStateOf(initialHost) }
    var port by remember { mutableStateOf(initialPort) }

    Dialog(onDismissRequest = onDismiss) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .background(RobotPalette.PaperBg)
                .border(1.dp, RobotPalette.InkPrimary)
                .padding(12.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            Text(text = "CONEXION IP DEL ROBOT", style = RobotTextStyles.PixelHeader.copy(fontSize = 14.sp))
            Text(text = "IPv4 O IPv6 (EJ. 192.168.4.1 / fe80::1)", style = RobotTextStyles.SectionCode)
            BasicTextField(
                value = ip,
                onValueChange = { ip = it },
                singleLine = true,
                textStyle = RobotTextStyles.TelemetryTabular,
                modifier = Modifier
                    .fillMaxWidth()
                    .background(RobotPalette.PaperSurfaceAlt)
                    .border(1.dp, RobotPalette.InkPrimary)
                    .padding(10.dp)
            )
            Text(text = "PUERTO WEBSOCKET (EJ. 8765)", style = RobotTextStyles.SectionCode)
            BasicTextField(
                value = port,
                onValueChange = { port = it.filter(Char::isDigit) },
                singleLine = true,
                textStyle = RobotTextStyles.TelemetryTabular,
                modifier = Modifier
                    .fillMaxWidth()
                    .background(RobotPalette.PaperSurfaceAlt)
                    .border(1.dp, RobotPalette.InkPrimary)
                    .padding(10.dp)
            )
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                Box(
                    modifier = Modifier
                        .weight(1f)
                        .background(RobotPalette.PaperSurfaceAlt)
                        .border(1.dp, RobotPalette.InkPrimary)
                        .clickable { onDismiss() }
                        .padding(vertical = 8.dp),
                    contentAlignment = Alignment.Center
                ) {
                    Text(text = "CERRAR", style = RobotTextStyles.LabelCaps)
                }
                Box(
                    modifier = Modifier
                        .weight(1f)
                        .background(RobotPalette.InkPrimary)
                        .border(1.dp, RobotPalette.InkPrimary)
                        .clickable {
                            onConnect(WsUrlHelper.buildWsUrl(ip, port))
                        }
                        .padding(vertical = 8.dp),
                    contentAlignment = Alignment.Center
                ) {
                    Text(text = "CONECTAR", style = RobotTextStyles.LabelCaps.copy(color = RobotPalette.OnInkText))
                }
            }
        }
    }
}

@Composable
private fun TrailHistoryDialog(
    trail: List<PoseDto>,
    totalDistanceM: Double,
    onClear: () -> Unit,
    onDismiss: () -> Unit
) {
    Dialog(onDismissRequest = onDismiss) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .background(RobotPalette.PaperBg)
                .border(1.dp, RobotPalette.InkPrimary)
                .padding(12.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            Text(text = "HISTORIAL DE RECORRIDO", style = RobotTextStyles.PixelHeader.copy(fontSize = 14.sp))
            Text(
                text = "PUNTOS: ${trail.size} | DISTANCIA TOTAL: ${"%.2f".format(totalDistanceM)} m",
                style = RobotTextStyles.TelemetryTabular
            )
            HorizontalDivider(thickness = 1.dp, color = RobotPalette.InkPrimary)
            LazyColumn(
                modifier = Modifier
                    .fillMaxWidth()
                    .heightIn(min = 120.dp, max = 260.dp)
            ) {
                if (trail.isEmpty()) {
                    item {
                        Text(
                            text = "Sin recorrido registrado todavía.",
                            style = RobotTextStyles.TelemetryTabular,
                            modifier = Modifier.padding(vertical = 8.dp)
                        )
                    }
                } else {
                    itemsIndexed(trail.asReversed()) { idx, pose ->
                        val stepNum = trail.size - idx
                        Text(
                            text = "#$stepNum  X:${"%.2f".format(pose.x)}m  Y:${"%.2f".format(pose.y)}m  ${"%.0f".format(pose.thetaDeg)}°",
                            style = RobotTextStyles.TelemetryTabular,
                            modifier = Modifier.padding(vertical = 2.dp)
                        )
                    }
                }
            }
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                Box(
                    modifier = Modifier
                        .weight(1f)
                        .background(RobotPalette.PaperSurfaceAlt)
                        .border(1.dp, RobotPalette.InkPrimary)
                        .clickable { onClear() }
                        .padding(vertical = 8.dp),
                    contentAlignment = Alignment.Center
                ) {
                    Text(text = "LIMPIAR", style = RobotTextStyles.LabelCaps)
                }
                Box(
                    modifier = Modifier
                        .weight(1f)
                        .background(RobotPalette.InkPrimary)
                        .border(1.dp, RobotPalette.InkPrimary)
                        .clickable { onDismiss() }
                        .padding(vertical = 8.dp),
                    contentAlignment = Alignment.Center
                ) {
                    Text(text = "CERRAR", style = RobotTextStyles.LabelCaps.copy(color = RobotPalette.OnInkText))
                }
            }
        }
    }
}

@Preview(showBackground = true)
@Composable
fun MapScreenPreview() {
    val state = MapUiState(
        linkState = LinkState.CONNECTED,
        floorplan = FloorplanDto(
            mapId = "piso_1_lab",
            name = "Planta 1",
            boundsM = BoundsDto(12.0, 8.0),
            walls = listOf(
                WallSegmentDto(0.0, 0.0, 12.0, 0.0),
                WallSegmentDto(12.0, 0.0, 12.0, 8.0),
                WallSegmentDto(12.0, 8.0, 0.0, 8.0),
                WallSegmentDto(0.0, 8.0, 0.0, 0.0)
            ),
            waypoints = listOf(
                WaypointDto("P1", "ENTRADA", 1.0, 1.0),
                WaypointDto("P3", "LABORATORIO", 6.2, 4.0)
            )
        ),
        telemetry = TelemetryDto(
            state = "AUTONOMO",
            pose = PoseDto(2.45, 1.82, 42.0),
            goal = GoalDto(6.2, 4.0, "LABORATORIO"),
            tof = TofDto(420, 980),
            battery = BatteryDto(7.85, 72),
            detections = listOf(DetectionDto("person", 0.85, distEstM = 1.4))
        )
    )
    RobotControlTheme {
        MapScreen(state = state, onMapTap = { _, _, _ -> }, onCancelGoal = {}, onEStop = {})
    }
}
