package com.ajv.robotcontrol.ui.components

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.ajv.robotcontrol.ui.theme.RobotControlTheme
import com.ajv.robotcontrol.ui.theme.RobotPalette
import com.ajv.robotcontrol.ui.theme.RobotTextStyles

/**
 * Compact top technical status rail with monochromatic pills and 1.dp divider.
 * Tapping the WS pill opens quick IP/Port connection settings.
 */
@Composable
fun StatusRail(
    linkLabel: String,
    isLinkHealthy: Boolean,
    modeLabel: String,
    batteryPct: Int,
    batteryVolts: Double,
    onLinkClick: () -> Unit = {},
    modifier: Modifier = Modifier
) {
    Column(
        modifier = modifier
            .fillMaxWidth()
            .background(RobotPalette.PaperBg)
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 10.dp, vertical = 5.dp),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Text(
                text = "NAV / ROVER",
                style = RobotTextStyles.PixelHeader.copy(fontSize = 13.sp)
            )
            Row(
                horizontalArrangement = Arrangement.spacedBy(5.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                StatusPill(
                    text = "WS:$linkLabel",
                    filled = isLinkHealthy,
                    alert = false,
                    onClick = onLinkClick
                )
                StatusPill(
                    text = modeLabel,
                    filled = true,
                    alert = modeLabel == "EMERGENCIA"
                )
                StatusPill(
                    text = "${batteryPct}% ${"%.1f".format(batteryVolts)}V",
                    filled = false,
                    alert = batteryVolts in 0.1..6.7
                )
            }
        }
        HorizontalDivider(thickness = 1.dp, color = RobotPalette.InkPrimary)
    }
}

@Composable
private fun StatusPill(
    text: String,
    filled: Boolean,
    alert: Boolean,
    onClick: (() -> Unit)? = null
) {
    val bgColor: Color = when {
        alert -> RobotPalette.AlertDanger
        filled -> RobotPalette.InkPrimary
        else -> RobotPalette.PaperSurfaceAlt
    }
    val textColor: Color = when {
        alert || filled -> RobotPalette.OnInkText
        else -> RobotPalette.InkPrimary
    }

    Box(
        modifier = Modifier
            .clip(RoundedCornerShape(50))
            .background(bgColor)
            .border(1.dp, if (alert) RobotPalette.AlertDanger else RobotPalette.InkPrimary, RoundedCornerShape(50))
            .then(if (onClick != null) Modifier.clickable { onClick() } else Modifier)
            .padding(horizontal = 7.dp, vertical = 2.dp)
    ) {
        Text(
            text = text,
            style = RobotTextStyles.PillMono.copy(color = textColor, fontSize = 9.sp),
            maxLines = 1
        )
    }
}

@Preview(showBackground = true)
@Composable
fun StatusRailPreview() {
    RobotControlTheme {
        StatusRail(
            linkLabel = "OK",
            isLinkHealthy = true,
            modeLabel = "AUTONOMO",
            batteryPct = 78,
            batteryVolts = 7.96
        )
    }
}
