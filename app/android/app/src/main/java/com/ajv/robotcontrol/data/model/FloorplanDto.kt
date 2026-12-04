package com.ajv.robotcontrol.data.model

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

@Serializable
data class FloorplanDto(
    @SerialName("map_id") val mapId: String,
    val name: String,
    @SerialName("resolution_m") val resolutionM: Double = 0.10,
    @SerialName("bounds_m") val boundsM: BoundsDto,
    val origin: OriginDto = OriginDto(),
    val walls: List<WallSegmentDto> = emptyList(),
    val doors: List<DoorDto> = emptyList(),
    val furniture: List<FurnitureDto> = emptyList(),
    val waypoints: List<WaypointDto> = emptyList()
)

@Serializable
data class BoundsDto(
    val width: Double,
    val height: Double
)

@Serializable
data class OriginDto(
    val x: Double = 0.0,
    val y: Double = 0.0,
    @SerialName("theta_deg") val thetaDeg: Double = 0.0
)

@Serializable
data class WallSegmentDto(
    val x1: Double,
    val y1: Double,
    val x2: Double,
    val y2: Double
)

@Serializable
data class DoorDto(
    val id: String = "",
    val x1: Double,
    val y1: Double,
    val x2: Double,
    val y2: Double,
    @SerialName("swing_dir") val swingDir: String = "in"
)

@Serializable
data class FurnitureDto(
    val id: String = "",
    val label: String = "",
    val x: Double,
    val y: Double,
    val width: Double,
    val height: Double,
    val kind: String = "desk"
)

@Serializable
data class WaypointDto(
    val id: String,
    val label: String,
    val x: Double,
    val y: Double
)
