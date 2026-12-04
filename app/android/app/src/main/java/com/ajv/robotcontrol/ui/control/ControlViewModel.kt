package com.ajv.robotcontrol.ui.control

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.ajv.robotcontrol.data.model.FloorplanDto
import com.ajv.robotcontrol.data.model.TelemetryDto
import com.ajv.robotcontrol.data.remote.LinkState
import com.ajv.robotcontrol.data.repository.RobotRepository
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.stateIn

data class ControlUiState(
    val linkState: LinkState = LinkState.DISCONNECTED,
    val telemetry: TelemetryDto = TelemetryDto(),
    val logs: List<String> = emptyList()
)

class ControlViewModel(
    private val repository: RobotRepository,
    private val originProvider: () -> FloorplanDto
) : ViewModel() {

    val uiState: StateFlow<ControlUiState> = combine(
        repository.linkState,
        repository.telemetry,
        repository.logs
    ) { link, telemetry, logs ->
        ControlUiState(linkState = link, telemetry = telemetry, logs = logs)
    }.stateIn(
        scope = viewModelScope,
        started = SharingStarted.WhileSubscribed(5_000),
        initialValue = ControlUiState()
    )

    fun setMode(mode: String) {
        repository.setMode(mode)
    }

    fun sendManualVel(linear: Double, angular: Double) {
        repository.sendManualVel(linear, angular)
    }

    fun stopManual() {
        repository.sendManualVel(0.0, 0.0)
    }

    fun resetOriginPose() {
        val origin = originProvider().origin
        repository.setPose(origin.x, origin.y, origin.thetaDeg)
    }

    fun clearObstacles() {
        repository.clearObstacles()
    }

    fun triggerEStop() {
        repository.sendEStop()
    }
}
