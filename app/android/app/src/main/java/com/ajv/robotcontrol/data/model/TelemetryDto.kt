package com.ajv.robotcontrol.data.model

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json

val RobotJson = Json {
    ignoreUnknownKeys = true
    encodeDefaults = true
}

@Serializable
data class TelemetryDto(
    val type: String = "TELEMETRY",
    @SerialName("ts_ms") val tsMs: Long = 0L,
    val state: String = "ESPERA",
    val pose: PoseDto = PoseDto(),
    val trail: List<List<Double>> = emptyList(),
    val goal: GoalDto? = null,
    val path: List<List<Double>> = emptyList(),
    val tof: TofDto = TofDto(),
    val battery: BatteryDto = BatteryDto(),
    val detections: List<DetectionDto> = emptyList(),
    @SerialName("learned_obstacles") val learnedObstacles: List<LearnedObstacleDto> = emptyList()
)

@Serializable
data class PoseDto(
    val x: Double = 0.0,
    val y: Double = 0.0,
    @SerialName("theta_deg") val thetaDeg: Double = 0.0
)

@Serializable
data class GoalDto(
    val x: Double,
    val y: Double,
    val label: String = ""
)

@Serializable
data class TofDto(
    @SerialName("front_mm") val frontMm: Int = 2000,
    @SerialName("rear_mm") val rearMm: Int = 2000
)

@Serializable
data class BatteryDto(
    val volts: Double = 0.0,
    val pct: Int = 0
)

@Serializable
data class DetectionDto(
    val label: String,
    val conf: Double = 0.0,
    val bbox: List<Int> = emptyList(),
    @SerialName("dist_est_m") val distEstM: Double = 0.0
)

@Serializable
data class LearnedObstacleDto(
    val x: Double,
    val y: Double,
    @SerialName("radius_m") val radiusM: Double = 0.15,
    val hits: Int = 1,
    val label: String = "obstacle"
)

@Serializable
data class AckDto(
    val type: String = "ACK",
    val ok: Boolean = true,
    val state: String? = null,
    val error: String? = null
)
