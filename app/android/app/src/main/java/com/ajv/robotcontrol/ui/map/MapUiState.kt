package com.ajv.robotcontrol.ui.map

import com.ajv.robotcontrol.data.model.FloorplanDto
import com.ajv.robotcontrol.data.model.PoseDto
import com.ajv.robotcontrol.data.model.TelemetryDto
import com.ajv.robotcontrol.data.remote.LinkState

data class MapUiState(
    val linkState: LinkState = LinkState.DISCONNECTED,
    val wsUrl: String = "ws://192.168.4.1:8765",
    val telemetry: TelemetryDto = TelemetryDto(),
    val floorplan: FloorplanDto? = null,
    val pendingGoalLabel: String? = null,
    val trailHistory: List<PoseDto> = emptyList(),
    val totalDistanceM: Double = 0.0
)
