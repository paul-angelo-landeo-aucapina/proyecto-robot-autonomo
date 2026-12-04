package com.ajv.robotcontrol

import com.ajv.robotcontrol.data.model.EStopCmd
import com.ajv.robotcontrol.data.model.RobotJson
import com.ajv.robotcontrol.data.model.TelemetryDto
import com.ajv.robotcontrol.data.remote.LinkState
import com.ajv.robotcontrol.data.remote.RobotWebSocketClient
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

class RobotWebSocketClientTest {

    private lateinit var server: MockWebServer

    @Before
    fun setup() {
        server = MockWebServer()
        server.start()
    }

    @After
    fun teardown() {
        server.shutdown()
    }

    @Test
    fun connect_receivesTelemetry_andSendsPriorityEStop() {
        val receivedTelemetry = CountDownLatch(1)
        val receivedEStop = CountDownLatch(1)
        var lastPoseX = 0.0
        var serverReceivedText = ""

        server.enqueue(
            MockResponse().withWebSocketUpgrade(object : WebSocketListener() {
                override fun onOpen(webSocket: WebSocket, response: Response) {
                    webSocket.send(
                        """
                        {
                          "type": "TELEMETRY",
                          "ts_ms": 1732980000123,
                          "state": "AUTONOMO",
                          "pose": { "x": 3.14, "y": 2.71, "theta_deg": 90.0 },
                          "tof": { "front_mm": 500, "rear_mm": 1200 },
                          "battery": { "volts": 7.9, "pct": 75 }
                        }
                        """.trimIndent()
                    )
                }

                override fun onMessage(webSocket: WebSocket, text: String) {
                    serverReceivedText = text
                    if (text.contains("\"E_STOP\"")) {
                        receivedEStop.countDown()
                    }
                }
            })
        )

        var latestTelemetry: TelemetryDto? = null
        val client = RobotWebSocketClient(
            onLinkStateChange = {},
            onTelemetry = { dto ->
                latestTelemetry = dto
                lastPoseX = dto.pose.x
                receivedTelemetry.countDown()
            },
            onLog = {}
        )

        val wsUrl = server.url("/").toString().replace("http://", "ws://")
        client.connect(wsUrl)

        assertTrue("Expected telemetry frame", receivedTelemetry.await(5, TimeUnit.SECONDS))
        assertEquals(3.14, lastPoseX, 0.001)
        assertEquals("AUTONOMO", latestTelemetry?.state)
        assertEquals(LinkState.CONNECTED, client.linkState)

        val sent = client.sendJson(RobotJson.encodeToString(EStopCmd.serializer(), EStopCmd()))
        assertTrue("Expected E_STOP to be queued", sent)
        assertTrue("Expected server to receive E_STOP", receivedEStop.await(5, TimeUnit.SECONDS))
        assertTrue(serverReceivedText.contains("\"cmd\":\"E_STOP\""))

        client.disconnect()
    }
}
