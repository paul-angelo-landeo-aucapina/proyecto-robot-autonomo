package com.ajv.robotcontrol.ui.components

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import com.ajv.robotcontrol.ui.theme.RobotControlTheme
import com.ajv.robotcontrol.ui.theme.RobotPalette
import com.ajv.robotcontrol.ui.theme.RobotTextStyles

/**
 * Functional monochrome barcode-style proximity gauge for front and rear ToF sensors.
 * Switches to AlertDanger (#C93B2B) when distance drops below 80 mm.
 */
@Composable
fun BarcodeGauge(
    frontMm: Int,
    rearMm: Int,
    modifier: Modifier = Modifier
) {
    val isCritical = frontMm in 1..79 || rearMm in 1..79
    val barColor = if (isCritical) RobotPalette.AlertDanger else RobotPalette.InkPrimary
    val clampedFront = frontMm.coerceIn(0, 2000)
    val clampedRear = rearMm.coerceIn(0, 2000)
    val proximityRatio = (1f - (minOf(clampedFront, clampedRear) / 2000f)).coerceIn(0.08f, 1f)

    Column(
        modifier = modifier
            .fillMaxWidth()
            .background(RobotPalette.PaperSurfaceAlt)
            .border(1.dp, RobotPalette.InkPrimary)
            .padding(horizontal = 8.dp, vertical = 6.dp),
        verticalArrangement = Arrangement.spacedBy(4.dp)
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween
        ) {
            Text(
                text = "TOF F:${frontMm}mm",
                style = RobotTextStyles.TelemetryTabular.copy(
                    color = if (frontMm in 1..79) RobotPalette.AlertDanger else RobotPalette.InkPrimary
                )
            )
            Text(
                text = "T:${rearMm}mm",
                style = RobotTextStyles.TelemetryTabular.copy(
                    color = if (rearMm in 1..79) RobotPalette.AlertDanger else RobotPalette.InkPrimary
                )
            )
        }
        Canvas(
            modifier = Modifier
                .fillMaxWidth()
                .height(14.dp)
        ) {
            val totalBars = 24
            val activeBars = (totalBars * proximityRatio).toInt().coerceAtLeast(1)
            val slotWidth = size.width / totalBars
            for (i in 0 until totalBars) {
                val widthFactor = when {
                    i % 5 == 0 -> 0.72f
                    i % 2 == 0 -> 0.48f
                    else -> 0.28f
                }
                val barW = slotWidth * widthFactor
                val color = if (i < activeBars) barColor else RobotPalette.GridLine
                drawRect(
                    color = color,
                    topLeft = Offset(x = i * slotWidth, y = 0f),
                    size = Size(width = barW, height = size.height)
                )
            }
        }
    }
}

@Preview(showBackground = true)
@Composable
fun BarcodeGaugePreview() {
    RobotControlTheme {
        BarcodeGauge(frontMm = 420, rearMm = 980)
    }
}
