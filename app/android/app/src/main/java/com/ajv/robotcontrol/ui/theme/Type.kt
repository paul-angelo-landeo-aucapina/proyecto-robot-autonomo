package com.ajv.robotcontrol.ui.theme

import androidx.compose.material3.Typography
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp
import com.ajv.robotcontrol.R

val PixelDisplayFont = FontFamily(
    Font(R.font.silkscreen_regular, FontWeight.Normal),
    Font(R.font.silkscreen_bold, FontWeight.Bold)
)

val EditorialSansFont = FontFamily(
    Font(R.font.space_grotesk_regular, FontWeight.Normal),
    Font(R.font.space_grotesk_semibold, FontWeight.SemiBold)
)

val TabularMonoFont = FontFamily(
    Font(R.font.jetbrains_mono_regular, FontWeight.Normal),
    Font(R.font.jetbrains_mono_bold, FontWeight.Bold)
)

object RobotTextStyles {
    val PixelHeader = TextStyle(
        fontFamily = PixelDisplayFont,
        fontWeight = FontWeight.Bold,
        fontSize = 16.sp,
        letterSpacing = 0.8.sp,
        color = RobotPalette.InkPrimary
    )

    val PixelCoordinate = TextStyle(
        fontFamily = PixelDisplayFont,
        fontWeight = FontWeight.Normal,
        fontSize = 20.sp,
        fontFeatureSettings = "tnum",
        color = RobotPalette.InkPrimary
    )

    val SectionCode = TextStyle(
        fontFamily = TabularMonoFont,
        fontWeight = FontWeight.Bold,
        fontSize = 11.sp,
        letterSpacing = 1.6.sp,
        color = RobotPalette.InkSecondary
    )

    val LabelCaps = TextStyle(
        fontFamily = EditorialSansFont,
        fontWeight = FontWeight.SemiBold,
        fontSize = 11.sp,
        letterSpacing = 0.6.sp,
        color = RobotPalette.InkPrimary
    )

    val TelemetryTabular = TextStyle(
        fontFamily = TabularMonoFont,
        fontWeight = FontWeight.Normal,
        fontSize = 12.sp,
        fontFeatureSettings = "tnum",
        color = RobotPalette.InkPrimary
    )

    val PillMono = TextStyle(
        fontFamily = TabularMonoFont,
        fontWeight = FontWeight.Bold,
        fontSize = 10.sp,
        letterSpacing = 0.8.sp,
        fontFeatureSettings = "tnum",
        color = RobotPalette.OnInkText
    )
}

val RobotTypography = Typography(
    headlineMedium = RobotTextStyles.PixelHeader,
    titleMedium = RobotTextStyles.SectionCode,
    labelMedium = RobotTextStyles.LabelCaps,
    bodyMedium = RobotTextStyles.TelemetryTabular
)
