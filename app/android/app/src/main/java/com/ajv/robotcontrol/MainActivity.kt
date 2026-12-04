package com.ajv.robotcontrol

import android.net.Uri
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.ajv.robotcontrol.data.repository.FloorplanRepository
import com.ajv.robotcontrol.data.repository.RobotRepository
import com.ajv.robotcontrol.ui.control.ControlScreen
import com.ajv.robotcontrol.ui.control.ControlViewModel
import com.ajv.robotcontrol.ui.floorplans.FloorplansScreen
import com.ajv.robotcontrol.ui.floorplans.FloorplansViewModel
import com.ajv.robotcontrol.ui.map.MapScreen
import com.ajv.robotcontrol.ui.map.MapViewModel
import com.ajv.robotcontrol.ui.theme.RobotControlTheme
import com.ajv.robotcontrol.ui.theme.RobotPalette
import com.ajv.robotcontrol.ui.theme.RobotTextStyles

class MainActivity : ComponentActivity() {

    private val robotRepository by lazy { RobotRepository() }
    private val floorplanRepository by lazy { FloorplanRepository(applicationContext) }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        val initialFloorplan = floorplanRepository.loadFromAssets("edificio_demo.json")
        val mapViewModel = MapViewModel(robotRepository, initialFloorplan)
        val controlViewModel = ControlViewModel(robotRepository) {
            mapViewModel.uiState.value.floorplan ?: initialFloorplan
        }
        val floorplansViewModel = FloorplansViewModel(
            robotRepository = robotRepository,
            floorplanRepository = floorplanRepository,
            initialFloorplan = initialFloorplan,
            onFloorplanChanged = { updated -> mapViewModel.updateFloorplan(updated) }
        )

        robotRepository.connect()

        setContent {
            RobotControlTheme {
                var selectedTab by remember { mutableIntStateOf(0) }
                val mapState by mapViewModel.uiState.collectAsStateWithLifecycle()
                val controlState by controlViewModel.uiState.collectAsStateWithLifecycle()
                val floorplansState by floorplansViewModel.uiState.collectAsStateWithLifecycle()

                val importLauncher = rememberLauncherForActivityResult(
                    contract = ActivityResultContracts.OpenDocument()
                ) { uri: Uri? ->
                    if (uri != null) {
                        contentResolver.openInputStream(uri)?.bufferedReader()?.use { reader ->
                            floorplansViewModel.importFloorplanJson(reader.readText())
                        }
                    }
                }

                Column(
                    modifier = Modifier
                        .fillMaxSize()
                        .background(RobotPalette.PaperBg)
                        .safeDrawingPadding()
                ) {
                    Box(modifier = Modifier.weight(1f)) {
                        when (selectedTab) {
                            0 -> MapScreen(
                                state = mapState,
                                onMapTap = { x, y, label -> mapViewModel.sendGoal(x, y, label) },
                                onCancelGoal = { mapViewModel.cancelGoal() },
                                onEStop = { mapViewModel.triggerEStop() },
                                onConnectUrl = { url -> mapViewModel.connectToUrl(url) },
                                onClearHistory = { mapViewModel.clearTrailHistory() }
                            )
                            1 -> ControlScreen(
                                state = controlState,
                                onSetMode = { mode -> controlViewModel.setMode(mode) },
                                onManualPress = { lin, ang -> controlViewModel.sendManualVel(lin, ang) },
                                onManualRelease = { controlViewModel.stopManual() },
                                onResetOrigin = { controlViewModel.resetOriginPose() },
                                onClearObstacles = { controlViewModel.clearObstacles() },
                                onEStop = { controlViewModel.triggerEStop() }
                            )
                            else -> FloorplansScreen(
                                state = floorplansState,
                                batteryPct = mapState.telemetry.battery.pct,
                                batteryVolts = mapState.telemetry.battery.volts,
                                modeLabel = mapState.telemetry.state,
                                onConnect = { url -> floorplansViewModel.connectToUrl(url) },
                                onDisconnect = { floorplansViewModel.disconnect() },
                                onSelectBundledMap = { name -> floorplansViewModel.loadBundledMap(name) },
                                onImportJsonClick = { importLauncher.launch(arrayOf("application/json", "*/*")) },
                                onGoToWaypoint = { wp ->
                                    floorplansViewModel.sendWaypointGoal(wp)
                                    selectedTab = 0
                                }
                            )
                        }
                    }

                    BottomNavBar(
                        selectedTab = selectedTab,
                        onSelectTab = { selectedTab = it }
                    )
                }
            }
        }
    }

    override fun onDestroy() {
        super.onDestroy()
        if (isFinishing) {
            robotRepository.disconnect()
        }
    }
}

@Composable
private fun BottomNavBar(
    selectedTab: Int,
    onSelectTab: (Int) -> Unit
) {
    val tabs = listOf("01 MAPA", "02 CONTROL", "03 CROQUIS")
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .background(RobotPalette.PaperBg)
    ) {
        HorizontalDivider(thickness = 1.dp, color = RobotPalette.InkPrimary)
        Row(modifier = Modifier.fillMaxWidth()) {
            tabs.forEachIndexed { index, title ->
                val active = index == selectedTab
                Box(
                    modifier = Modifier
                        .weight(1f)
                        .background(if (active) RobotPalette.InkPrimary else RobotPalette.PaperBg)
                        .border(0.5.dp, RobotPalette.InkPrimary)
                        .clickable { onSelectTab(index) }
                        .padding(vertical = 10.dp),
                    contentAlignment = Alignment.Center
                ) {
                    Text(
                        text = title,
                        style = RobotTextStyles.LabelCaps.copy(
                            color = if (active) RobotPalette.OnInkText else RobotPalette.InkPrimary
                        )
                    )
                }
            }
        }
    }
}
