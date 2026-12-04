package com.ajv.robotcontrol.ui.components

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.calculateCentroidSize
import androidx.compose.foundation.gestures.calculatePan
import androidx.compose.foundation.gestures.calculateZoom
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.rotate
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.input.pointer.positionChanged
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.text.TextMeasurer
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.IntSize
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.ajv.robotcontrol.data.model.BoundsDto
import com.ajv.robotcontrol.data.model.DoorDto
import com.ajv.robotcontrol.data.model.FloorplanDto
import com.ajv.robotcontrol.data.model.FurnitureDto
import com.ajv.robotcontrol.data.model.GoalDto
import com.ajv.robotcontrol.data.model.LearnedObstacleDto
import com.ajv.robotcontrol.data.model.PoseDto
import com.ajv.robotcontrol.data.model.TelemetryDto
import com.ajv.robotcontrol.data.model.WallSegmentDto
import com.ajv.robotcontrol.data.model.WaypointDto
import com.ajv.robotcontrol.domain.geometry.WorldCanvasMapper
import com.ajv.robotcontrol.ui.theme.RobotControlTheme
import com.ajv.robotcontrol.ui.theme.RobotPalette
import com.ajv.robotcontrol.ui.theme.RobotTextStyles
import kotlin.math.abs
import kotlin.math.hypot

/**
 * Interactive 2D indoor floorplan canvas rendered with pure Compose Canvas.
 * Handles pan, pinch-zoom, and tap-to-goal in a single unified gesture detector
 * so taps on waypoints or free coordinates are never swallowed.
 */
@Composable
fun CroquisCanvas(
    floorplan: FloorplanDto,
    telemetry: TelemetryDto,
    trailHistory: List<PoseDto> = emptyList(),
    onMapTap: (x: Double, y: Double, label: String) -> Unit,
    modifier: Modifier = Modifier
) {
    var canvasSize by remember { mutableStateOf(IntSize(1, 1)) }
    var zoom by remember { mutableFloatStateOf(1f) }
    var panX by remember { mutableFloatStateOf(0f) }
    var panY by remember { mutableFloatStateOf(0f) }
    var lastTapWorld by remember { mutableStateOf<Pair<Double, Double>?>(null) }
    val textMeasurer = rememberTextMeasurer()

    val mapper = remember(floorplan, canvasSize, zoom, panX, panY) {
        WorldCanvasMapper(
            worldWidthM = floorplan.boundsM.width.toFloat(),
            worldHeightM = floorplan.boundsM.height.toFloat(),
            canvasWidthPx = canvasSize.width.toFloat(),
            canvasHeightPx = canvasSize.height.toFloat(),
            paddingPx = 22f,
            zoom = zoom,
            panX = panX,
            panY = panY
        )
    }

    val currentMapper by rememberUpdatedState(mapper)
    val currentFloorplan by rememberUpdatedState(floorplan)
    val currentOnMapTap by rememberUpdatedState(onMapTap)

    Box(
        modifier = modifier
            .background(RobotPalette.PaperSurfaceAlt)
            .border(1.dp, RobotPalette.InkPrimary)
            .onSizeChanged { canvasSize = it }
            .pointerInput(Unit) {
                val touchSlop = viewConfiguration.touchSlop
                awaitEachGesture {
                    val down = awaitFirstDown(requireUnconsumed = false)
                    val downPos = down.position
                    var totalDrag = 0f
                    var isMultiTouch = false
                    var lastPos = downPos

                    do {
                        val event = awaitPointerEvent()
                        val pressedCount = event.changes.count { it.pressed }
                        if (pressedCount > 1) {
                            isMultiTouch = true
                        }
                        if (isMultiTouch || totalDrag > touchSlop) {
                            val zoomChange = event.calculateZoom()
                            val panChange = event.calculatePan()
                            if (zoomChange != 1f || panChange != Offset.Zero) {
                                zoom = (zoom * zoomChange).coerceIn(0.6f, 5.0f)
                                panX += panChange.x
                                panY += panChange.y
                                event.changes.forEach { if (it.positionChanged()) it.consume() }
                            }
                        } else {
                            val change = event.changes.firstOrNull { it.id == down.id }
                            if (change != null) {
                                totalDrag += (change.position - lastPos).getDistance()
                                lastPos = change.position
                                if (totalDrag > touchSlop) {
                                    val panDelta = change.position - downPos
                                    panX += panDelta.x
                                    panY += panDelta.y
                                    change.consume()
                                }
                            }
                        }
                    } while (event.changes.any { it.pressed })

                    // Single-finger tap without significant drag -> select goal or waypoint
                    if (!isMultiTouch && totalDrag <= touchSlop) {
                        val (wx, wy) = currentMapper.canvasToWorld(downPos.x, downPos.y)
                        val fp = currentFloorplan
                        val clampedX = wx.toDouble().coerceIn(0.0, fp.boundsM.width)
                        val clampedY = wy.toDouble().coerceIn(0.0, fp.boundsM.height)
                        if (wx >= -0.4f && wx <= fp.boundsM.width + 0.4f &&
                            wy >= -0.4f && wy <= fp.boundsM.height + 0.4f
                        ) {
                            val nearestWp = fp.waypoints.minByOrNull { wp ->
                                hypot(wp.x - clampedX, wp.y - clampedY)
                            }
                            if (nearestWp != null && hypot(nearestWp.x - clampedX, nearestWp.y - clampedY) < 0.85) {
                                lastTapWorld = nearestWp.x to nearestWp.y
                                currentOnMapTap(nearestWp.x, nearestWp.y, nearestWp.label)
                            } else {
                                lastTapWorld = clampedX to clampedY
                                currentOnMapTap(
                                    clampedX,
                                    clampedY,
                                    "(${"%.2f".format(clampedX)}, ${"%.2f".format(clampedY)})"
                                )
                            }
                        }
                    }
                }
            }
    ) {
        Canvas(modifier = Modifier.fillMaxSize()) {
            drawMetricGrid(mapper, floorplan)
            drawFurniture(mapper, floorplan.furniture, textMeasurer)
            val trailPoints = if (telemetry.trail.size >= 2) {
                telemetry.trail
            } else {
                trailHistory.map { listOf(it.x, it.y) }
            }
            drawTrail(mapper, trailPoints)
            drawPlannedPath(mapper, telemetry.path)
            drawLearnedObstacles(mapper, telemetry.learnedObstacles)
            drawWalls(mapper, floorplan.walls)
            drawDoors(mapper, floorplan.doors)
            drawWaypoints(mapper, floorplan.waypoints, textMeasurer)
            val activeGoal = telemetry.goal ?: lastTapWorld?.let { (tx, ty) -> GoalDto(tx, ty, "DESTINO") }
            activeGoal?.let { drawGoalCrosshair(mapper, it) }
            drawRobot(mapper, telemetry.pose)
            drawCornerReticles(size)
        }

        if (abs(zoom - 1f) > 0.05f || abs(panX) > 4f || abs(panY) > 4f) {
            Box(
                modifier = Modifier
                    .align(Alignment.TopEnd)
                    .padding(6.dp)
                    .background(RobotPalette.PaperBg)
                    .border(1.dp, RobotPalette.InkPrimary)
                    .clickable {
                        zoom = 1f
                        panX = 0f
                        panY = 0f
                    }
                    .padding(horizontal = 6.dp, vertical = 3.dp)
            ) {
                Text(text = "1X", style = RobotTextStyles.SectionCode)
            }
        }
    }
}

private fun androidx.compose.ui.graphics.drawscope.DrawScope.drawMetricGrid(
    mapper: WorldCanvasMapper,
    floorplan: FloorplanDto
) {
    val w = floorplan.boundsM.width.toFloat()
    val h = floorplan.boundsM.height.toFloat()
    var x = 0f
    while (x <= w + 0.001f) {
        val (cx1, cy1) = mapper.worldToCanvas(x, 0f)
        val (cx2, cy2) = mapper.worldToCanvas(x, h)
        drawLine(RobotPalette.GridLine, Offset(cx1, cy1), Offset(cx2, cy2), strokeWidth = 1f)
        x += 0.5f
    }
    var y = 0f
    while (y <= h + 0.001f) {
        val (cx1, cy1) = mapper.worldToCanvas(0f, y)
        val (cx2, cy2) = mapper.worldToCanvas(w, y)
        drawLine(RobotPalette.GridLine, Offset(cx1, cy1), Offset(cx2, cy2), strokeWidth = 1f)
        y += 0.5f
    }
}

private fun androidx.compose.ui.graphics.drawscope.DrawScope.drawWalls(
    mapper: WorldCanvasMapper,
    walls: List<WallSegmentDto>
) {
    for (wall in walls) {
        val (x1, y1) = mapper.worldToCanvas(wall.x1.toFloat(), wall.y1.toFloat())
        val (x2, y2) = mapper.worldToCanvas(wall.x2.toFloat(), wall.y2.toFloat())
        drawLine(
            color = RobotPalette.InkPrimary,
            start = Offset(x1, y1),
            end = Offset(x2, y2),
            strokeWidth = 2.6.dp.toPx()
        )
    }
}

private fun androidx.compose.ui.graphics.drawscope.DrawScope.drawFurniture(
    mapper: WorldCanvasMapper,
    furniture: List<FurnitureDto>,
    textMeasurer: TextMeasurer
) {
    val dash = PathEffect.dashPathEffect(floatArrayOf(6f, 4f), 0f)
    for (item in furniture) {
        val (left, bottom) = mapper.worldToCanvas(item.x.toFloat(), item.y.toFloat())
        val (right, top) = mapper.worldToCanvas(
            (item.x + item.width).toFloat(),
            (item.y + item.height).toFloat()
        )
        val rectW = (right - left).coerceAtLeast(1f)
        val rectH = (bottom - top).coerceAtLeast(1f)
        drawRect(
            color = RobotPalette.PaperBg.copy(alpha = 0.7f),
            topLeft = Offset(left, top),
            size = Size(rectW, rectH)
        )
        drawRect(
            color = RobotPalette.InkSecondary,
            topLeft = Offset(left, top),
            size = Size(rectW, rectH),
            style = Stroke(width = 1.dp.toPx(), pathEffect = dash)
        )
        if (item.label.isNotBlank() && rectW > 18f) {
            val measured = textMeasurer.measure(
                text = item.label,
                style = RobotTextStyles.LabelCaps.copy(fontSize = 8.sp, color = RobotPalette.InkSecondary)
            )
            if (measured.size.width <= rectW + 8f) {
                drawText(
                    textLayoutResult = measured,
                    topLeft = Offset(
                        left + (rectW - measured.size.width) / 2f,
                        top + (rectH - measured.size.height) / 2f
                    )
                )
            }
        }
    }
}

private fun androidx.compose.ui.graphics.drawscope.DrawScope.drawDoors(
    mapper: WorldCanvasMapper,
    doors: List<DoorDto>
) {
    for (door in doors) {
        val (x1, y1) = mapper.worldToCanvas(door.x1.toFloat(), door.y1.toFloat())
        val (x2, y2) = mapper.worldToCanvas(door.x2.toFloat(), door.y2.toFloat())
        val widthPx = hypot((x2 - x1).toDouble(), (y2 - y1).toDouble()).toFloat()
        drawLine(
            color = RobotPalette.PaperBg,
            start = Offset(x1, y1),
            end = Offset(x2, y2),
            strokeWidth = 3.2.dp.toPx()
        )
        drawArc(
            color = RobotPalette.InkSecondary,
            startAngle = 180f,
            sweepAngle = 90f,
            useCenter = false,
            topLeft = Offset(minOf(x1, x2), minOf(y1, y2) - widthPx),
            size = Size(widthPx * 2f, widthPx * 2f),
            style = Stroke(width = 1.dp.toPx())
        )
    }
}

private fun androidx.compose.ui.graphics.drawscope.DrawScope.drawWaypoints(
    mapper: WorldCanvasMapper,
    waypoints: List<WaypointDto>,
    textMeasurer: TextMeasurer
) {
    val boxSize = 9.dp.toPx()
    for (wp in waypoints) {
        val (cx, cy) = mapper.worldToCanvas(wp.x.toFloat(), wp.y.toFloat())
        drawCircle(
            color = RobotPalette.AccentCopper.copy(alpha = 0.16f),
            radius = 12.dp.toPx(),
            center = Offset(cx, cy)
        )
        drawRect(
            color = RobotPalette.PaperBg,
            topLeft = Offset(cx - boxSize / 2f, cy - boxSize / 2f),
            size = Size(boxSize, boxSize)
        )
        drawRect(
            color = RobotPalette.InkPrimary,
            topLeft = Offset(cx - boxSize / 2f, cy - boxSize / 2f),
            size = Size(boxSize, boxSize),
            style = Stroke(width = 1.6.dp.toPx())
        )
        val labelResult = textMeasurer.measure(
            text = "${wp.id} ${wp.label}",
            style = RobotTextStyles.LabelCaps.copy(fontSize = 9.sp)
        )
        drawText(
            textLayoutResult = labelResult,
            topLeft = Offset(cx + boxSize * 0.7f, cy - labelResult.size.height / 2f)
        )
    }
}

private fun androidx.compose.ui.graphics.drawscope.DrawScope.drawTrail(
    mapper: WorldCanvasMapper,
    trail: List<List<Double>>
) {
    if (trail.size < 2) return
    val path = Path()
    trail.forEachIndexed { idx, pt ->
        if (pt.size >= 2) {
            val (cx, cy) = mapper.worldToCanvas(pt[0].toFloat(), pt[1].toFloat())
            if (idx == 0) path.moveTo(cx, cy) else path.lineTo(cx, cy)
        }
    }
    drawPath(
        path = path,
        color = RobotPalette.InkSecondary,
        style = Stroke(
            width = 1.8.dp.toPx(),
            pathEffect = PathEffect.dashPathEffect(floatArrayOf(8f, 5f), 0f)
        )
    )
}

private fun androidx.compose.ui.graphics.drawscope.DrawScope.drawPlannedPath(
    mapper: WorldCanvasMapper,
    points: List<List<Double>>
) {
    if (points.size < 2) return
    val path = Path()
    points.forEachIndexed { idx, pt ->
        if (pt.size >= 2) {
            val (cx, cy) = mapper.worldToCanvas(pt[0].toFloat(), pt[1].toFloat())
            if (idx == 0) path.moveTo(cx, cy) else path.lineTo(cx, cy)
        }
    }
    drawPath(
        path = path,
        color = RobotPalette.AccentCopper,
        style = Stroke(width = 2.4.dp.toPx())
    )
}

private fun androidx.compose.ui.graphics.drawscope.DrawScope.drawLearnedObstacles(
    mapper: WorldCanvasMapper,
    obstacles: List<LearnedObstacleDto>
) {
    for (obs in obstacles) {
        val (cx, cy) = mapper.worldToCanvas(obs.x.toFloat(), obs.y.toFloat())
        val rPx = mapper.metersToPixels(obs.radiusM.toFloat()).coerceAtLeast(6f)
        val color = if (obs.hits >= 4) RobotPalette.AlertDanger else RobotPalette.InkPrimary
        drawCircle(
            color = color.copy(alpha = 0.25f),
            radius = rPx,
            center = Offset(cx, cy)
        )
        drawCircle(
            color = color,
            radius = rPx,
            center = Offset(cx, cy),
            style = Stroke(width = 1.2.dp.toPx())
        )
    }
}

private fun androidx.compose.ui.graphics.drawscope.DrawScope.drawGoalCrosshair(
    mapper: WorldCanvasMapper,
    goal: GoalDto
) {
    val (gx, gy) = mapper.worldToCanvas(goal.x.toFloat(), goal.y.toFloat())
    val arm = 8.dp.toPx()
    drawCircle(
        color = RobotPalette.AccentCopper,
        radius = 5.dp.toPx(),
        center = Offset(gx, gy),
        style = Stroke(width = 1.8.dp.toPx())
    )
    drawLine(RobotPalette.AccentCopper, Offset(gx - arm, gy), Offset(gx + arm, gy), strokeWidth = 1.5.dp.toPx())
    drawLine(RobotPalette.AccentCopper, Offset(gx, gy - arm), Offset(gx, gy + arm), strokeWidth = 1.5.dp.toPx())
}

private fun androidx.compose.ui.graphics.drawscope.DrawScope.drawRobot(
    mapper: WorldCanvasMapper,
    pose: PoseDto
) {
    val (rx, ry) = mapper.worldToCanvas(pose.x.toFloat(), pose.y.toFloat())
    val wPx = mapper.metersToPixels(0.150f).coerceAtLeast(14f)
    val hPx = mapper.metersToPixels(0.149f).coerceAtLeast(14f)

    rotate(degrees = -pose.thetaDeg.toFloat(), pivot = Offset(rx, ry)) {
        drawRect(
            color = RobotPalette.PaperBg,
            topLeft = Offset(rx - wPx / 2f, ry - hPx / 2f),
            size = Size(wPx, hPx)
        )
        drawRect(
            color = RobotPalette.InkPrimary,
            topLeft = Offset(rx - wPx / 2f, ry - hPx / 2f),
            size = Size(wPx, hPx),
            style = Stroke(width = 2.dp.toPx())
        )
        drawLine(
            color = RobotPalette.AccentCopper,
            start = Offset(rx, ry),
            end = Offset(rx + wPx * 0.9f, ry),
            strokeWidth = 2.4.dp.toPx()
        )
    }
}

private fun androidx.compose.ui.graphics.drawscope.DrawScope.drawCornerReticles(size: Size) {
    val len = 10.dp.toPx()
    val pad = 6.dp.toPx()
    val c: Color = RobotPalette.InkSecondary
    val sw = 1.dp.toPx()
    drawLine(c, Offset(pad, pad), Offset(pad + len, pad), sw)
    drawLine(c, Offset(pad, pad), Offset(pad, pad + len), sw)
    drawLine(c, Offset(size.width - pad, pad), Offset(size.width - pad - len, pad), sw)
    drawLine(c, Offset(size.width - pad, pad), Offset(size.width - pad, pad + len), sw)
    drawLine(c, Offset(pad, size.height - pad), Offset(pad + len, size.height - pad), sw)
    drawLine(c, Offset(pad, size.height - pad), Offset(pad, size.height - pad - len), sw)
    drawLine(c, Offset(size.width - pad, size.height - pad), Offset(size.width - pad - len, size.height - pad), sw)
    drawLine(c, Offset(size.width - pad, size.height - pad), Offset(size.width - pad, size.height - pad - len), sw)
}

@Preview(showBackground = true)
@Composable
fun CroquisCanvasPreview() {
    val demoMap = FloorplanDto(
        mapId = "piso_1_lab",
        name = "Edificio Demo",
        boundsM = BoundsDto(12.0, 8.0),
        walls = listOf(
            WallSegmentDto(0.0, 0.0, 12.0, 0.0),
            WallSegmentDto(12.0, 0.0, 12.0, 8.0),
            WallSegmentDto(12.0, 8.0, 0.0, 8.0),
            WallSegmentDto(0.0, 8.0, 0.0, 0.0),
            WallSegmentDto(4.5, 0.0, 4.5, 5.2)
        ),
        waypoints = listOf(
            WaypointDto("P1", "ENTRADA", 1.0, 1.0),
            WaypointDto("P3", "LABORATORIO", 6.2, 4.0)
        )
    )
    val demoTel = TelemetryDto(
        state = "AUTONOMO",
        pose = PoseDto(2.45, 1.82, 35.0),
        goal = GoalDto(6.2, 4.0, "LABORATORIO"),
        path = listOf(listOf(2.45, 1.82), listOf(4.5, 6.2), listOf(6.2, 4.0))
    )
    RobotControlTheme {
        CroquisCanvas(
            floorplan = demoMap,
            telemetry = demoTel,
            onMapTap = { _, _, _ -> },
            modifier = Modifier
                .fillMaxWidth()
                .height(340.dp)
        )
    }
}
