package com.ajv.robotcontrol.ui.floorplans

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.ajv.robotcontrol.data.model.FloorplanDto
import com.ajv.robotcontrol.data.model.WaypointDto
import com.ajv.robotcontrol.data.remote.LinkState
import com.ajv.robotcontrol.data.repository.FloorplanRepository
import com.ajv.robotcontrol.data.repository.RobotRepository
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.stateIn

data class FloorplansUiState(
    val linkState: LinkState = LinkState.DISCONNECTED,
    val wsUrl: String = "ws://192.168.4.1:8765",
    val activeFloorplan: FloorplanDto,
    val bundledMaps: List<String> = emptyList(),
    val statusMessage: String? = null
)

class FloorplansViewModel(
    private val robotRepository: RobotRepository,
    private val floorplanRepository: FloorplanRepository,
    initialFloorplan: FloorplanDto,
    private val onFloorplanChanged: (FloorplanDto) -> Unit
) : ViewModel() {

    private val activeMapFlow = MutableStateFlow(initialFloorplan)
    private val statusMsgFlow = MutableStateFlow<String?>(null)
    private val bundled = floorplanRepository.listBundledMaps()

    val uiState: StateFlow<FloorplansUiState> = combine(
        robotRepository.linkState,
        robotRepository.wsUrl,
        activeMapFlow,
        statusMsgFlow
    ) { link, url, fp, msg ->
        FloorplansUiState(
            linkState = link,
            wsUrl = url,
            activeFloorplan = fp,
            bundledMaps = bundled,
            statusMessage = msg
        )
    }.stateIn(
        scope = viewModelScope,
        started = SharingStarted.WhileSubscribed(5_000),
        initialValue = FloorplansUiState(
            activeFloorplan = initialFloorplan,
            bundledMaps = bundled
        )
    )

    fun connectToUrl(url: String) {
        robotRepository.connect(url)
    }

    fun disconnect() {
        robotRepository.disconnect()
    }

    fun loadBundledMap(fileName: String) {
        try {
            val loaded = floorplanRepository.loadFromAssets(fileName)
            activeMapFlow.value = loaded
            onFloorplanChanged(loaded)
            statusMsgFlow.value = "Croquis cargado: ${loaded.name}"
        } catch (ex: Exception) {
            statusMsgFlow.value = "Error leyendo $fileName: ${ex.message}"
        }
    }

    fun importFloorplanJson(rawJson: String) {
        try {
            val loaded = floorplanRepository.parseJson(rawJson)
            activeMapFlow.value = loaded
            onFloorplanChanged(loaded)
            statusMsgFlow.value = "Croquis importado: ${loaded.name}"
        } catch (ex: Exception) {
            statusMsgFlow.value = "JSON inválido: ${ex.message}"
        }
    }

    fun sendWaypointGoal(wp: WaypointDto) {
        robotRepository.sendGoal(wp.x, wp.y, wp.label)
    }
}
