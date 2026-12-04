package com.ajv.robotcontrol.ui.theme

import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Shapes
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.unit.dp

private val RobotColorScheme = lightColorScheme(
    primary = RobotPalette.InkPrimary,
    onPrimary = RobotPalette.OnInkText,
    secondary = RobotPalette.AccentCopper,
    onSecondary = RobotPalette.OnInkText,
    background = RobotPalette.PaperBg,
    onBackground = RobotPalette.InkPrimary,
    surface = RobotPalette.PaperBg,
    onSurface = RobotPalette.InkPrimary,
    surfaceVariant = RobotPalette.PaperSurfaceAlt,
    onSurfaceVariant = RobotPalette.InkSecondary,
    error = RobotPalette.AlertDanger,
    onError = RobotPalette.OnInkText,
    outline = RobotPalette.InkPrimary
)

private val FlatShapes = Shapes(
    extraSmall = RoundedCornerShape(0.dp),
    small = RoundedCornerShape(0.dp),
    medium = RoundedCornerShape(0.dp),
    large = RoundedCornerShape(0.dp),
    extraLarge = RoundedCornerShape(0.dp)
)

@Composable
fun RobotControlTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = RobotColorScheme,
        typography = RobotTypography,
        shapes = FlatShapes,
        content = content
    )
}
