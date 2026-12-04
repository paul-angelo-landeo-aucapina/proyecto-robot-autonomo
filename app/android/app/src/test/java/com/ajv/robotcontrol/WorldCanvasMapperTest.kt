package com.ajv.robotcontrol

import com.ajv.robotcontrol.domain.geometry.WorldCanvasMapper
import org.junit.Assert.assertEquals
import org.junit.Test

class WorldCanvasMapperTest {

    @Test
    fun worldToCanvas_and_canvasToWorld_roundTrip_withZoomAndPan() {
        val mapper = WorldCanvasMapper(
            worldWidthM = 12.0f,
            worldHeightM = 8.0f,
            canvasWidthPx = 1080f,
            canvasHeightPx = 720f,
            paddingPx = 40f,
            zoom = 1.5f,
            panX = 32f,
            panY = -18f
        )

        val worldX = 6.2f
        val worldY = 4.0f
        val (cx, cy) = mapper.worldToCanvas(worldX, worldY)
        val (wx, wy) = mapper.canvasToWorld(cx, cy)

        assertEquals(worldX, wx, 0.001f)
        assertEquals(worldY, wy, 0.001f)
    }

    @Test
    fun worldOrigin_isBelowTopEdge_andHigherWorldY_hasSmallerCanvasY() {
        val mapper = WorldCanvasMapper(
            worldWidthM = 12.0f,
            worldHeightM = 8.0f,
            canvasWidthPx = 1000f,
            canvasHeightPx = 800f,
            paddingPx = 40f
        )

        val (x0, y0) = mapper.worldToCanvas(0f, 0f)
        val (xTop, yTop) = mapper.worldToCanvas(12f, 8f)

        assert(xTop > x0) { "Expected xTop ($xTop) > x0 ($x0)" }
        assert(y0 > yTop) { "Expected Cartesian Y inversion: y0 ($y0) > yTop ($yTop)" }
    }

    @Test
    fun metersToPixels_scalesWithZoom() {
        val base = WorldCanvasMapper(12f, 8f, 1080f, 720f, paddingPx = 40f, zoom = 1f)
        val zoomed = WorldCanvasMapper(12f, 8f, 1080f, 720f, paddingPx = 40f, zoom = 2f)

        assertEquals(base.metersToPixels(1f) * 2f, zoomed.metersToPixels(1f), 0.01f)
    }
}
