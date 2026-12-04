package com.ajv.robotcontrol

import com.ajv.robotcontrol.data.model.ClearObstaclesCmd
import com.ajv.robotcontrol.data.model.EStopCmd
import com.ajv.robotcontrol.data.model.FloorplanDto
import com.ajv.robotcontrol.data.model.ManualVelCmd
import com.ajv.robotcontrol.data.model.RobotJson
import com.ajv.robotcontrol.data.model.SetGoalCmd
import com.ajv.robotcontrol.data.model.SetModeCmd
import com.ajv.robotcontrol.data.model.TelemetryDto
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test

class ProtocolSerializationTest {

    @Test
    fun decodeTelemetry_parsesFullRobotRuntimePayload() {
        val raw = """
            {
              "type": "TELEMETRY",
              "ts_ms": 1732980000123,
              "state": "AUTONOMO",
              "pose": { "x": 2.45, "y": 1.82, "theta_deg": 42.5 },
              "trail": [[1.0, 1.0], [2.45, 1.82]],
              "goal": { "x": 8.50, "y": 4.00, "label": "LABORATORIO" },
              "path": [[2.45, 1.82], [3.50, 6.50], [8.50, 4.00]],
              "tof": { "front_mm": 640, "rear_mm": 1420 },
              "battery": { "volts": 7.82, "pct": 71 },
              "detections": [
                { "label": "person", "conf": 0.84, "bbox": [110, 40, 205, 215], "dist_est_m": 1.35 }
              ],
              "learned_obstacles": [
                { "x": 3.10, "y": 3.40, "radius_m": 0.18, "hits": 5 }
              ]
            }
        """.trimIndent()

        val telemetry = RobotJson.decodeFromString<TelemetryDto>(raw)
        assertEquals("AUTONOMO", telemetry.state)
        assertEquals(2.45, telemetry.pose.x, 0.001)
        assertEquals(42.5, telemetry.pose.thetaDeg, 0.001)
        assertNotNull(telemetry.goal)
        assertEquals("LABORATORIO", telemetry.goal?.label)
        assertEquals(3, telemetry.path.size)
        assertEquals(640, telemetry.tof.frontMm)
        assertEquals(71, telemetry.battery.pct)
        assertEquals(1, telemetry.detections.size)
        assertEquals(1, telemetry.learnedObstacles.size)
    }

    @Test
    fun decodeFloorplan_parsesEdificioDemoSchema() {
        val raw = """
            {
              "map_id": "piso_1_lab",
              "name": "Edificio Principal - Planta 1",
              "resolution_m": 0.10,
              "bounds_m": { "width": 12.0, "height": 8.0 },
              "origin": { "x": 1.0, "y": 1.0, "theta_deg": 0.0 },
              "walls": [
                { "x1": 0.0, "y1": 0.0, "x2": 12.0, "y2": 0.0 }
              ],
              "waypoints": [
                { "id": "P1", "label": "ENTRADA", "x": 1.0, "y": 1.0 }
              ]
            }
        """.trimIndent()

        val map = RobotJson.decodeFromString<FloorplanDto>(raw)
        assertEquals("piso_1_lab", map.mapId)
        assertEquals(12.0, map.boundsM.width, 0.001)
        assertEquals(1, map.walls.size)
        assertEquals("ENTRADA", map.waypoints.first().label)
    }

    @Test
    fun decodeFloorplan_parsesOptionalDoorsAndFurniture() {
        val raw = """
            {
              "map_id": "salon_estaciones_3x4",
              "name": "Salon 3x4m",
              "resolution_m": 0.05,
              "bounds_m": { "width": 3.0, "height": 4.0 },
              "doors": [
                { "id": "PUERTA", "x1": 2.15, "y1": 0.0, "x2": 2.85, "y2": 0.0, "swing_dir": "in" }
              ],
              "furniture": [
                { "id": "P1", "label": "P1", "x": 0.05, "y": 3.20, "width": 0.40, "height": 0.65, "kind": "desk" }
              ]
            }
        """.trimIndent()

        val map = RobotJson.decodeFromString<FloorplanDto>(raw)
        assertEquals(1, map.doors.size)
        assertEquals("PUERTA", map.doors.first().id)
        assertEquals(1, map.furniture.size)
        assertEquals("P1", map.furniture.first().label)
    }

    @Test
    fun encodeCommands_includeExpectedCmdDiscriminator() {
        val setGoal = RobotJson.encodeToString(SetGoalCmd.serializer(), SetGoalCmd(x = 6.2, y = 4.0, label = "LABORATORIO"))
        val setMode = RobotJson.encodeToString(SetModeCmd.serializer(), SetModeCmd(mode = "MANUAL"))
        val manualVel = RobotJson.encodeToString(ManualVelCmd.serializer(), ManualVelCmd(linear = 0.45, angular = -0.30))
        val eStop = RobotJson.encodeToString(EStopCmd.serializer(), EStopCmd())
        val clearObs = RobotJson.encodeToString(ClearObstaclesCmd.serializer(), ClearObstaclesCmd())

        assertTrue(setGoal.contains("\"cmd\":\"SET_GOAL\""))
        assertTrue(setMode.contains("\"cmd\":\"SET_MODE\""))
        assertTrue(manualVel.contains("\"cmd\":\"MANUAL_VEL\""))
        assertTrue(eStop.contains("\"cmd\":\"E_STOP\""))
        assertTrue(clearObs.contains("\"cmd\":\"CLEAR_OBSTACLES\""))
    }
}
