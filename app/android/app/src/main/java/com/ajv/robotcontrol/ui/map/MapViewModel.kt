package com.ajv.robotcontrol.ui.map

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.ajv.robotcontrol.data.model.FloorplanDto
import com.ajv.robotcontrol.data.repository.RobotRepository
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.stateIn

class MapViewModel(
    private val repository: RobotRepository,
    initialFloorplan: FloorplanDto
) : ViewModel() {

    private val floorplanFlow = MutableStateFlow(initialFloorplan)
    private val pendingLabelFlow = MutableStateFlow<String?>(null)

    val uiState: StateFlow<MapUiState> = combine(
        repository.linkState,
        repository.wsUrl,
        repository.telemetry,
        floorplanFlow,
        pendingLabelFlow,
        repository.trailHistory,
        repository.totalDistanceM
    ) { values ->
        @Suppress("UNCHECKED_CAST")
        MapUiState(
            linkState = values[0] as com.ajv.robotcontrol.data.remote.LinkState,
            wsUrl = values[1] as String,
            telemetry = values[2] as com.ajv.robotcontrol.data.model.TelemetryDto,
            floorplan = values[3] as FloorplanDto?,
            pendingGoalLabel = values[4] as String?,
            trailHistory = values[5] as List<com.ajv.robotcontrol.data.model.PoseDto>,
            totalDistanceM = values[6] as Double
        )
    }.stateIn(
        scope = viewModelScope,
        started = SharingStarted.WhileSubscribed(5_000),
        initialValue = MapUiState(floorplan = initialFloorplan)
    )

    fun updateFloorplan(floorplan: FloorplanDto) {
        floorplanFlow.value = floorplan
    }

    fun sendGoal(x: Double, y: Double, label: String) {
        pendingLabelFlow.value = label
        repository.sendGoal(x, y, label)
    }

    fun cancelGoal() {
        pendingLabelFlow.value = null
        repository.cancelGoal()
    }

    fun triggerEStop() {
        repository.sendEStop()
    }

    fun connectToUrl(url: String) {
        repository.connect(url)
    }

    fun clearTrailHistory() {
        repository.clearTrailHistory()
    }
}
