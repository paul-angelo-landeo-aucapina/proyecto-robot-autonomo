package com.ajv.robotcontrol

import com.ajv.robotcontrol.data.remote.WsUrlHelper
import org.junit.Assert.assertEquals
import org.junit.Test

class WsUrlHelperTest {

    @Test
    fun buildWsUrl_handlesIpv4AndIpv6() {
        assertEquals("ws://192.168.4.1:8765", WsUrlHelper.buildWsUrl("192.168.4.1", "8765"))
        assertEquals("ws://[2001:db8::1]:8765", WsUrlHelper.buildWsUrl("2001:db8::1", "8765"))
        assertEquals("ws://[fe80::1a2b]:9000", WsUrlHelper.buildWsUrl("[fe80::1a2b]", "9000"))
        assertEquals("ws://[::1]:8765", WsUrlHelper.buildWsUrl("::1", ""))
    }

    @Test
    fun parseHostAndPort_extractsIpv4AndIpv6Cleanly() {
        assertEquals("192.168.4.1" to "8765", WsUrlHelper.parseHostAndPort("ws://192.168.4.1:8765"))
        assertEquals("2001:db8::1" to "8765", WsUrlHelper.parseHostAndPort("ws://[2001:db8::1]:8765"))
        assertEquals("fe80::1" to "9001", WsUrlHelper.parseHostAndPort("ws://[fe80::1]:9001"))
        assertEquals("fe80::1" to "8765", WsUrlHelper.parseHostAndPort("ws://fe80::1"))
    }
}
