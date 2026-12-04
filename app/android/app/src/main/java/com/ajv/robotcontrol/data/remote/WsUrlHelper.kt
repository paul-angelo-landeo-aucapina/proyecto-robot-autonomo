package com.ajv.robotcontrol.data.remote

/**
 * Shared helper for parsing and formatting WebSocket URLs supporting both IPv4 and IPv6 hosts.
 */
object WsUrlHelper {

    fun parseHostAndPort(wsUrl: String): Pair<String, String> {
        val raw = wsUrl.trim().removePrefix("ws://").removePrefix("wss://")
        if (raw.startsWith("[")) {
            val endBracket = raw.indexOf(']')
            if (endBracket > 0) {
                val host = raw.substring(1, endBracket)
                val rest = raw.substring(endBracket + 1)
                val port = rest.removePrefix(":").takeIf { it.isNotBlank() && it.all(Char::isDigit) } ?: "8765"
                return host to port
            }
        }
        val colonCount = raw.count { it == ':' }
        return if (colonCount > 1) {
            // Bare IPv6 address without brackets or port
            raw to "8765"
        } else {
            val host = raw.substringBefore(":")
            val port = raw.substringAfter(":", "8765").takeIf { it.isNotBlank() && it.all(Char::isDigit) } ?: "8765"
            host to port
        }
    }

    fun buildWsUrl(host: String, port: String): String {
        val cleanHost = host.trim()
            .removePrefix("ws://")
            .removePrefix("wss://")
            .removePrefix("[")
            .removeSuffix("]")
            .trim()
        val cleanPort = port.trim().filter(Char::isDigit).ifBlank { "8765" }
        return if (cleanHost.contains(':')) {
            "ws://[$cleanHost]:$cleanPort"
        } else {
            "ws://$cleanHost:$cleanPort"
        }
    }
}
