package com.pramod.attendpro.ui.theme

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp

object BrandColors {
    // OHC Services Light Theme Palette (Matching Client Screenshots — Strictly NO Black Theme)
    val Background = Color(0xFFF1F6FA)
    val Surface = Color(0xFFFFFFFF)
    val SurfaceVariant = Color(0xFFEAF2F8)
    val Border = Color(0xFFE2E8F0)
    val BorderStrong = Color(0xFFCBD5E1)

    // OHC Brand Gradient & Primary Accents (Emerald-Teal -> Ocean Blue)
    val HeaderTealStart = Color(0xFF059669)
    val HeaderBlueEnd = Color(0xFF0284C7)

    val Primary = Color(0xFF0D9488)        // Crisp OHC Teal
    val PrimaryDark = Color(0xFF1E2952)    // OHC Table Header Deep Indigo-Navy
    val PrimaryLight = Color(0xFFCCFBF1)   // Soft Mint-Teal Tint
    val PrimaryBorder = Color(0xFF99F6E4)

    // Secondary Sky / Ocean Blue Accent
    val Secondary = Color(0xFF0284C7)
    val SecondaryLight = Color(0xFFE0F2FE)

    // Warm Cream Form Card Highlight (Matches OHC Add Holiday / From-To / Missed Punch cards)
    val WarmFormBg = Color(0xFFFEF9E7)
    val WarmFormBorder = Color(0xFFFCD34D)

    // Text Hierarchy (Clean Dark Slate on Crisp White)
    val TextPrimary = Color(0xFF0F172A)
    val TextSecondary = Color(0xFF475569)
    val TextMuted = Color(0xFF64748B)

    // Semantic Status Colors (Matching OHC Screenshot Cards & Badges)
    val OfficeGreen = Color(0xFF16A34A)
    val OfficeGreenBg = Color(0xFFECFDF5)
    val OfficeGreenBorder = Color(0xFFA7F3D0)

    val WfhBlue = Color(0xFF0284C7)
    val WfhBlueBg = Color(0xFFE0F2FE)
    val WfhBlueBorder = Color(0xFFBAE6FD)

    val PendingAmber = Color(0xFFF59E0B)
    val PendingAmberBg = Color(0xFFFEF9E7)
    val PendingAmberBorder = Color(0xFFFDE68A)

    val LateOrange = Color(0xFFEA580C)
    val LateOrangeBg = Color(0xFFFFF7ED)

    val DangerRed = Color(0xFFDC2626)
    val DangerRedBg = Color(0xFFFEF2F2)
    val DangerRedBorder = Color(0xFFFECACA)

    val HalfDayTeal = Color(0xFF0891B2)
    val HalfDayTealBg = Color(0xFFECFEFF)

    val LeaveMagenta = Color(0xFFDB2777)
    val LeaveMagentaBg = Color(0xFFFDF2F8)

    val AvatarPalette = listOf(
        Color(0xFF0D9488),
        Color(0xFF0284C7),
        Color(0xFF7C3AED),
        Color(0xFF16A34A),
        Color(0xFFD97706),
        Color(0xFFDB2777),
        Color(0xFF1E2952)
    )

    fun avatarColorFor(seed: String): Color {
        val idx = (seed.hashCode().let { if (it < 0) -it else it }) % AvatarPalette.size
        return AvatarPalette[idx]
    }
}

private val AttendProLightColorScheme = lightColorScheme(
    primary = BrandColors.Primary,
    onPrimary = Color.White,
    primaryContainer = BrandColors.PrimaryLight,
    onPrimaryContainer = BrandColors.PrimaryDark,
    secondary = BrandColors.Secondary,
    onSecondary = Color.White,
    secondaryContainer = BrandColors.SecondaryLight,
    onSecondaryContainer = Color(0xFF075985),
    tertiary = BrandColors.PendingAmber,
    onTertiary = Color.White,
    background = BrandColors.Background,
    onBackground = BrandColors.TextPrimary,
    surface = BrandColors.Surface,
    onSurface = BrandColors.TextPrimary,
    surfaceVariant = BrandColors.SurfaceVariant,
    onSurfaceVariant = BrandColors.TextSecondary,
    outline = BrandColors.Border,
    outlineVariant = BrandColors.BorderStrong,
    error = BrandColors.DangerRed,
    onError = Color.White,
    errorContainer = BrandColors.DangerRedBg,
    onErrorContainer = BrandColors.DangerRed,
    inverseSurface = Color.White,
    inverseOnSurface = BrandColors.TextPrimary,
    inversePrimary = BrandColors.Primary
)

private val AttendProTypography = Typography(
    headlineMedium = TextStyle(
        fontWeight = FontWeight.Bold,
        fontSize = 24.sp,
        lineHeight = 30.sp,
        color = BrandColors.TextPrimary
    ),
    headlineSmall = TextStyle(
        fontWeight = FontWeight.Bold,
        fontSize = 20.sp,
        lineHeight = 26.sp,
        color = BrandColors.TextPrimary
    ),
    titleLarge = TextStyle(
        fontWeight = FontWeight.SemiBold,
        fontSize = 18.sp,
        lineHeight = 24.sp,
        color = BrandColors.TextPrimary
    ),
    titleMedium = TextStyle(
        fontWeight = FontWeight.SemiBold,
        fontSize = 15.sp,
        lineHeight = 21.sp,
        color = BrandColors.TextPrimary
    ),
    titleSmall = TextStyle(
        fontWeight = FontWeight.SemiBold,
        fontSize = 13.sp,
        lineHeight = 18.sp,
        color = BrandColors.TextPrimary
    ),
    bodyLarge = TextStyle(
        fontWeight = FontWeight.Normal,
        fontSize = 15.sp,
        lineHeight = 22.sp,
        color = BrandColors.TextPrimary
    ),
    bodyMedium = TextStyle(
        fontWeight = FontWeight.Normal,
        fontSize = 13.sp,
        lineHeight = 19.sp,
        color = BrandColors.TextSecondary
    ),
    labelMedium = TextStyle(
        fontWeight = FontWeight.SemiBold,
        fontSize = 12.sp,
        lineHeight = 16.sp
    ),
    labelSmall = TextStyle(
        fontWeight = FontWeight.Medium,
        fontSize = 11.sp,
        lineHeight = 14.sp
    )
)

@Composable
fun AttendProTheme(content: @Composable () -> Unit) {
    // Always enforce crisp OHC Services Light Theme
    MaterialTheme(
        colorScheme = AttendProLightColorScheme,
        typography = AttendProTypography,
        content = content
    )
}
