package com.ajv.robotcontrol.data.repository

import com.ajv.robotcontrol.data.model.CancelGoalCmd
import com.ajv.robotcontrol.data.model.ClearObstaclesCmd
import com.ajv.robotcontrol.data.model.EStopCmd
import com.ajv.robotcontrol.data.model.ManualVelCmd
import com.ajv.robotcontrol.data.model.PoseDto
import com.ajv.robotcontrol.data.model.RobotJson
import com.ajv.robotcontrol.data.model.SetGoalCmd
import com.ajv.robotcontrol.data.model.SetModeCmd
import com.ajv.robotcontrol.data.model.SetPoseCmd
import com.ajv.robotcontrol.data.model.TelemetryDto
import com.ajv.robotcontrol.data.remote.LinkState
import com.ajv.robotcontrol.data.remote.RobotWebSocketClient
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import kotlin.math.hypot

/**
 * Single source of truth for robot WebSocket connection, live telemetry, and event logs.
 */
class RobotRepository {

    private val _linkState = MutableStateFlow(LinkState.DISCONNECTED)
    val linkState: StateFlow<LinkState> = _linkState.asStateFlow()

    private val _telemetry = MutableStateFlow(TelemetryDto())
    val telemetry: StateFlow<TelemetryDto> = _telemetry.asStateFlow()

    private val _wsUrl = MutableStateFlow("ws://192.168.4.1:8765")
    val wsUrl: StateFlow<String> = _wsUrl.asStateFlow()

    private val _logs = MutableStateFlow<List<String>>(emptyList())
    val logs: StateFlow<List<String>> = _logs.asStateFlow()

    private val _trailHistory = MutableStateFlow<List<PoseDto>>(emptyList())
    val trailHistory: StateFlow<List<PoseDto>> = _trailHistory.asStateFlow()

    private val _totalDistanceM = MutableStateFlow(0.0)
    val totalDistanceM: StateFlow<Double> = _totalDistanceM.asStateFlow()

    private var lastObstacleCount = 0
    private var lastMode = "ESPERA"

    private val wsClient = RobotWebSocketClient(
        onLinkStateChange = { state -> _linkState.value = state },
        onTelemetry = { dto ->
            _telemetry.value = dto
            recordTrailPose(dto.pose)
            if (dto.state != lastMode) {
                lastMode = dto.state
                appendLog("Modo -> ${dto.state}")
            }
            if (dto.learnedObstacles.size > lastObstacleCount) {
                val newest = dto.learnedObstacles.last()
                appendLog("Obstáculo aprendido en (${"%.2f".format(newest.x)}, ${"%.2f".format(newest.y)})")
            }
            lastObstacleCount = dto.learnedObstacles.size
        },
        onLog = { msg -> appendLog(msg) }
    )

    private fun recordTrailPose(pose: PoseDto) {
        val current = _trailHistory.value
        if (current.isEmpty()) {
            _trailHistory.value = listOf(pose)
            return
        }
        val prev = current.last()
        val dist = hypot(pose.x - prev.x, pose.y - prev.y)
        if (dist >= 0.05) {
            _totalDistanceM.value += dist
            _trailHistory.value = (current + pose).takeLast(500)
        }
    }

    fun clearTrailHistory() {
        _trailHistory.value = emptyList()
        _totalDistanceM.value = 0.0
        appendLog("Historial de recorrido limpiado")
    }

    fun connect(url: String = _wsUrl.value) {
        val clean = url.trim()
        _wsUrl.value = clean
        wsClient.connect(clean)
    }

    fun disconnect() {
        wsClient.disconnect()
    }

    fun sendGoal(x: Double, y: Double, label: String) {
        val payload = RobotJson.encodeToString(SetGoalCmd.serializer(), SetGoalCmd(x = x, y = y, label = label))
        if (wsClient.sendJson(payload)) {
            appendLog("Objetivo enviado: $label (${"%.2f".format(x)}, ${"%.2f".format(y)})")
        }
    }

    fun cancelGoal() {
        val payload = RobotJson.encodeToString(CancelGoalCmd.serializer(), CancelGoalCmd())
        if (wsClient.sendJson(payload)) {
            appendLog("Objetivo cancelado")
        }
    }

    fun setMode(mode: String) {
        val payload = RobotJson.encodeToString(SetModeCmd.serializer(), SetModeCmd(mode = mode))
        wsClient.sendJson(payload)
    }

    fun sendManualVel(linear: Double, angular: Double) {
        val isZeroStop = linear == 0.0 && angular == 0.0
        if (_telemetry.value.state != "MANUAL" && !isZeroStop) return
        val payload = RobotJson.encodeToString(
            ManualVelCmd.serializer(),
            ManualVelCmd(
                linear = linear.coerceIn(-1.0, 1.0),
                angular = angular.coerceIn(-1.0, 1.0)
            )
        )
        wsClient.sendJson(payload)
    }

    fun sendEStop() {
        val payload = RobotJson.encodeToString(EStopCmd.serializer(), EStopCmd())
        wsClient.sendJson(payload)
        appendLog("E-STOP activado por operario")
    }

    fun setPose(x: Double, y: Double, thetaDeg: Double) {
        val payload = RobotJson.encodeToString(SetPoseCmd.serializer(), SetPoseCmd(x = x, y = y, thetaDeg = thetaDeg))
        if (wsClient.sendJson(payload)) {
            appendLog("Origen calibrado en (${"%.2f".format(x)}, ${"%.2f".format(y)})")
        }
    }

    fun clearObstacles() {
        val payload = RobotJson.encodeToString(ClearObstaclesCmd.serializer(), ClearObstaclesCmd())
        if (wsClient.sendJson(payload)) {
            appendLog("Obstáculos aprendidos limpiados")
        }
    }

    private fun appendLog(message: String) {
        val ts = SimpleDateFormat("HH:mm:ss", Locale.US).format(Date())
        val entry = "[$ts] $message"
        _logs.value = (listOf(entry) + _logs.value).take(40)
    }
}
