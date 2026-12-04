package com.ajv.robotcontrol.data.remote

import com.ajv.robotcontrol.data.model.AckDto
import com.ajv.robotcontrol.data.model.RobotJson
import com.ajv.robotcontrol.data.model.TelemetryDto
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import java.util.concurrent.Executors
import java.util.concurrent.ScheduledExecutorService
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicInteger

enum class LinkState {
    DISCONNECTED,
    CONNECTING,
    CONNECTED
}

/**
 * Persistent OkHttp WebSocket client with exponential backoff reconnection
 * for communicating with robot_runtime.py (ws://<IP>:8765).
 */
class RobotWebSocketClient(
    private val onLinkStateChange: (LinkState) -> Unit,
    private val onTelemetry: (TelemetryDto) -> Unit,
    private val onAck: (AckDto) -> Unit = {},
    private val onLog: (String) -> Unit = {}
) {
    private val client: OkHttpClient = OkHttpClient.Builder()
        .connectTimeout(5, TimeUnit.SECONDS)
        .readTimeout(0, TimeUnit.MILLISECONDS)
        .build()

    private val scheduler: ScheduledExecutorService = Executors.newSingleThreadScheduledExecutor()
    private val manualClose = AtomicBoolean(false)
    private val reconnectAttempt = AtomicInteger(0)

    @Volatile
    var linkState: LinkState = LinkState.DISCONNECTED
        private set

    @Volatile
    private var currentUrl: String = "ws://192.168.4.1:8765"

    @Volatile
    private var activeSocket: WebSocket? = null

    fun connect(url: String) {
        currentUrl = url.trim()
        manualClose.set(false)
        reconnectAttempt.set(0)
        openSocket()
    }

    fun disconnect() {
        manualClose.set(true)
        activeSocket?.close(1000, "User disconnect")
        activeSocket = null
        updateLinkState(LinkState.DISCONNECTED)
    }

    fun sendJson(payload: String): Boolean {
        val ws = activeSocket ?: return false
        return ws.send(payload)
    }

    private fun openSocket() {
        if (manualClose.get()) return
        activeSocket?.cancel()
        updateLinkState(LinkState.CONNECTING)

        val request = Request.Builder().url(currentUrl).build()
        activeSocket = client.newWebSocket(request, object : WebSocketListener() {
            override fun onOpen(webSocket: WebSocket, response: Response) {
                if (webSocket !== activeSocket) return
                reconnectAttempt.set(0)
                updateLinkState(LinkState.CONNECTED)
                onLog("Conectado a $currentUrl")
            }

            override fun onMessage(webSocket: WebSocket, text: String) {
                if (webSocket !== activeSocket) return
                handleIncoming(text)
            }

            override fun onClosing(webSocket: WebSocket, code: Int, reason: String) {
                webSocket.close(1000, null)
            }

            override fun onClosed(webSocket: WebSocket, code: Int, reason: String) {
                if (webSocket !== activeSocket) return
                updateLinkState(LinkState.DISCONNECTED)
                scheduleReconnect()
            }

            override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
                if (webSocket !== activeSocket) return
                updateLinkState(LinkState.DISCONNECTED)
                onLog("Error WS: ${t.message ?: "conexión perdida"}")
                scheduleReconnect()
            }
        })
    }

    private fun handleIncoming(raw: String) {
        try {
            val elem = RobotJson.parseToJsonElement(raw).jsonObject
            val type = elem["type"]?.jsonPrimitive?.content ?: ""
            when {
                type == "TELEMETRY" || elem.containsKey("pose") -> {
                    val dto = RobotJson.decodeFromString(TelemetryDto.serializer(), raw)
                    onTelemetry(dto)
                }
                type == "ACK" -> {
                    val ack = RobotJson.decodeFromString(AckDto.serializer(), raw)
                    onAck(ack)
                    if (!ack.ok && ack.error != null) {
                        onLog("Robot rechazó comando: ${ack.error}")
                    }
                }
            }
        } catch (ex: Exception) {
            onLog("Trama JSON inválida: ${ex.message}")
        }
    }

    private fun scheduleReconnect() {
        if (manualClose.get()) return
        val attempt = reconnectAttempt.getAndIncrement()
        val delaySec = (1L shl attempt.coerceAtMost(3)).coerceAtMost(10L)
        scheduler.schedule({
            if (!manualClose.get()) {
                openSocket()
            }
        }, delaySec, TimeUnit.SECONDS)
    }

    private fun updateLinkState(state: LinkState) {
        linkState = state
        onLinkStateChange(state)
    }
}
