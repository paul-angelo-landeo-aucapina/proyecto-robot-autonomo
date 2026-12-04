package com.ajv.robotcontrol.ui.floorplans

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import com.ajv.robotcontrol.data.model.BoundsDto
import com.ajv.robotcontrol.data.model.FloorplanDto
import com.ajv.robotcontrol.data.model.WaypointDto
import com.ajv.robotcontrol.data.remote.LinkState
import com.ajv.robotcontrol.data.remote.WsUrlHelper
import com.ajv.robotcontrol.ui.components.StatusRail
import com.ajv.robotcontrol.ui.theme.RobotControlTheme
import com.ajv.robotcontrol.ui.theme.RobotPalette
import com.ajv.robotcontrol.ui.theme.RobotTextStyles

@Composable
fun FloorplansScreen(
    state: FloorplansUiState,
    batteryPct: Int,
    batteryVolts: Double,
    modeLabel: String,
    onConnect: (String) -> Unit,
    onDisconnect: () -> Unit,
    onSelectBundledMap: (String) -> Unit,
    onImportJsonClick: () -> Unit,
    onGoToWaypoint: (WaypointDto) -> Unit,
    modifier: Modifier = Modifier
) {
    val (initialHost, initialPort) = remember(state.wsUrl) { WsUrlHelper.parseHostAndPort(state.wsUrl) }
    var ipInput by remember(state.wsUrl) { mutableStateOf(initialHost) }
    var portInput by remember(state.wsUrl) { mutableStateOf(initialPort) }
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
            modeLabel = modeLabel,
            batteryPct = batteryPct,
            batteryVolts = batteryVolts
        )

        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(12.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp)
        ) {
            Text(text = "03 CROQUIS Y CONEXION", style = RobotTextStyles.SectionCode)

            // WebSocket endpoint configuration
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .background(RobotPalette.PaperSurfaceAlt)
                    .border(1.dp, RobotPalette.InkPrimary)
                    .padding(10.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                Text(text = "SERVIDOR WEBSOCKET (IP Y PUERTO)", style = RobotTextStyles.LabelCaps)
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    Column(modifier = Modifier.weight(2f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                        Text(text = "IPv4 / IPv6 ROBOT O PC", style = RobotTextStyles.SectionCode)
                        BasicTextField(
                            value = ipInput,
                            onValueChange = { ipInput = it },
                            singleLine = true,
                            textStyle = RobotTextStyles.TelemetryTabular,
                            modifier = Modifier
                                .fillMaxWidth()
                                .background(RobotPalette.PaperBg)
                                .border(1.dp, RobotPalette.InkPrimary)
                                .padding(9.dp)
                        )
                    }
                    Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                        Text(text = "PUERTO", style = RobotTextStyles.SectionCode)
                        BasicTextField(
                            value = portInput,
                            onValueChange = { portInput = it.filter(Char::isDigit) },
                            singleLine = true,
                            textStyle = RobotTextStyles.TelemetryTabular,
                            modifier = Modifier
                                .fillMaxWidth()
                                .background(RobotPalette.PaperBg)
                                .border(1.dp, RobotPalette.InkPrimary)
                                .padding(9.dp)
                        )
                    }
                }
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    FlatButton(
                        label = "CONECTAR",
                        filled = true,
                        onClick = {
                            onConnect(WsUrlHelper.buildWsUrl(ipInput, portInput))
                        },
                        modifier = Modifier.weight(1f)
                    )
                    FlatButton(
                        label = "DESCONECTAR",
                        filled = false,
                        onClick = onDisconnect,
                        modifier = Modifier.weight(1f)
                    )
                }
            }

            // Floorplan file selector
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .border(1.dp, RobotPalette.InkPrimary)
                    .padding(10.dp),
                verticalArrangement = Arrangement.spacedBy(6.dp)
            ) {
                Text(
                    text = "PLANO ACTIVO: ${state.activeFloorplan.name.uppercase()}",
                    style = RobotTextStyles.LabelCaps
                )
                Text(
                    text = "AREA: ${state.activeFloorplan.boundsM.width}m x ${state.activeFloorplan.boundsM.height}m",
                    style = RobotTextStyles.TelemetryTabular
                )
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    state.bundledMaps.forEach { fileName ->
                        FlatButton(
                            label = fileName,
                            filled = false,
                            onClick = { onSelectBundledMap(fileName) },
                            modifier = Modifier.weight(1f)
                        )
                    }
                    FlatButton(
                        label = "IMPORTAR .JSON",
                        filled = true,
                        onClick = onImportJsonClick,
                        modifier = Modifier.weight(1f)
                    )
                }
                state.statusMessage?.let { msg ->
                    Text(text = msg, style = RobotTextStyles.TelemetryTabular.copy(color = RobotPalette.AccentCopper))
                }
            }

            // Waypoints list with IR AQUI
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .weight(1f)
                    .border(1.dp, RobotPalette.InkPrimary)
                    .padding(10.dp)
            ) {
                Text(text = "PUNTOS NOMBRADOS (WAYPOINTS)", style = RobotTextStyles.SectionCode)
                HorizontalDivider(
                    modifier = Modifier.padding(vertical = 6.dp),
                    thickness = 1.dp,
                    color = RobotPalette.GridLine
                )
                LazyColumn(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    items(state.activeFloorplan.waypoints) { wp ->
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .background(RobotPalette.PaperSurfaceAlt)
                                .border(1.dp, RobotPalette.InkPrimary)
                                .padding(horizontal = 10.dp, vertical = 8.dp),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Column {
                                Text(text = "${wp.id} — ${wp.label}", style = RobotTextStyles.LabelCaps)
                                Text(
                                    text = "(${"%.2f".format(wp.x)} m, ${"%.2f".format(wp.y)} m)",
                                    style = RobotTextStyles.TelemetryTabular
                                )
                            }
                            Box(
                                modifier = Modifier
                                    .background(RobotPalette.AccentCopper)
                                    .border(1.dp, RobotPalette.InkPrimary)
                                    .clickable { onGoToWaypoint(wp) }
                                    .padding(horizontal = 12.dp, vertical = 6.dp)
                            ) {
                                Text(
                                    text = "IR AQUI",
                                    style = RobotTextStyles.LabelCaps.copy(color = RobotPalette.OnInkText)
                                )
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun FlatButton(
    label: String,
    filled: Boolean,
    onClick: () -> Unit,
    modifier: Modifier = Modifier
) {
    Box(
        modifier = modifier
            .background(if (filled) RobotPalette.InkPrimary else RobotPalette.PaperBg)
            .border(1.dp, RobotPalette.InkPrimary)
            .clickable { onClick() }
            .padding(vertical = 8.dp, horizontal = 6.dp),
        contentAlignment = Alignment.Center
    ) {
        Text(
            text = label,
            style = RobotTextStyles.LabelCaps.copy(
                color = if (filled) RobotPalette.OnInkText else RobotPalette.InkPrimary
            ),
            maxLines = 1
        )
    }
}

@Preview(showBackground = true)
@Composable
fun FloorplansScreenPreview() {
    RobotControlTheme {
        FloorplansScreen(
            state = FloorplansUiState(
                linkState = LinkState.CONNECTED,
                activeFloorplan = FloorplanDto(
                    mapId = "piso_1",
                    name = "Edificio Principal - Planta 1",
                    boundsM = BoundsDto(12.0, 8.0),
                    waypoints = listOf(
                        WaypointDto("P1", "ENTRADA", 1.0, 1.0),
                        WaypointDto("P3", "LABORATORIO", 6.2, 4.0)
                    )
                ),
                bundledMaps = listOf("edificio_demo.json")
            ),
            batteryPct = 78,
            batteryVolts = 7.96,
            modeLabel = "ESPERA",
            onConnect = {},
            onDisconnect = {},
            onSelectBundledMap = {},
            onImportJsonClick = {},
            onGoToWaypoint = {}
        )
    }
}
