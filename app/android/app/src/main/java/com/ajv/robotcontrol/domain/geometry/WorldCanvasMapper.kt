package com.ajv.robotcontrol.domain.geometry

import kotlin.math.max
import kotlin.math.min

/**
 * Pure coordinate transformer between metric building world coordinates (meters, Y-up)
 * and Android Compose Canvas coordinates (pixels, Y-down), supporting zoom and pan.
 */
class WorldCanvasMapper(
    val worldWidthM: Float,
    val worldHeightM: Float,
    val canvasWidthPx: Float,
    val canvasHeightPx: Float,
    val paddingPx: Float = 28f,
    val zoom: Float = 1f,
    val panX: Float = 0f,
    val panY: Float = 0f
) {
    private val usableWidth = max(1f, canvasWidthPx - 2f * paddingPx)
    private val usableHeight = max(1f, canvasHeightPx - 2f * paddingPx)
    private val baseScale = min(
        usableWidth / max(0.1f, worldWidthM),
        usableHeight / max(0.1f, worldHeightM)
    )
    private val effectiveScale = baseScale * zoom.coerceIn(0.5f, 6f)

    private val originOffsetX: Float
    private val originOffsetY: Float

    init {
        val drawnWidth = worldWidthM * effectiveScale
        val drawnHeight = worldHeightM * effectiveScale
        originOffsetX = (canvasWidthPx - drawnWidth) / 2f + panX
        originOffsetY = (canvasHeightPx + drawnHeight) / 2f + panY
    }

    fun worldToCanvas(wx: Float, wy: Float): Pair<Float, Float> {
        val cx = originOffsetX + wx * effectiveScale
        val cy = originOffsetY - wy * effectiveScale
        return cx to cy
    }

    fun canvasToWorld(cx: Float, cy: Float): Pair<Float, Float> {
        val wx = (cx - originOffsetX) / effectiveScale
        val wy = (originOffsetY - cy) / effectiveScale
        return wx to wy
    }

    fun metersToPixels(meters: Float): Float = meters * effectiveScale
}
