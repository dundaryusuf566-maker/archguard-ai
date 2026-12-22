package io.github.dundaryusuf566maker.archguard

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

// The same brand colours as the browser dashboard (dashboard.html).
private val Light = lightColorScheme(
    primary = Color(0xFF5144D9),
    onPrimary = Color.White,
    primaryContainer = Color(0xFFE6E3FF),
    onPrimaryContainer = Color(0xFF1C1366),
    secondary = Color(0xFF067967),
    onSecondary = Color.White,
    error = Color(0xFFBC304A),
    onError = Color.White,
    errorContainer = Color(0xFFFFE9EE),
    onErrorContainer = Color(0xFF5E0F1F),
    background = Color(0xFFF5F7FB),
    onBackground = Color(0xFF19243A),
    surface = Color.White,
    onSurface = Color(0xFF19243A),
    surfaceVariant = Color(0xFFEBEFF6),
    onSurfaceVariant = Color(0xFF56657E),
    outline = Color(0xFFDCE3EC),
)

private val Dark = darkColorScheme(
    primary = Color(0xFF8B80FF),
    onPrimary = Color(0xFF0B1020),
    primaryContainer = Color(0xFF252A55),
    onPrimaryContainer = Color(0xFFE6E3FF),
    secondary = Color(0xFF4FD8B9),
    onSecondary = Color(0xFF0B1020),
    error = Color(0xFFFF8FA5),
    onError = Color(0xFF0B1020),
    errorContainer = Color(0xFF45192A),
    onErrorContainer = Color(0xFFFFD9E0),
    background = Color(0xFF0B1020),
    onBackground = Color(0xFFE7EBF5),
    surface = Color(0xFF121A2E),
    onSurface = Color(0xFFE7EBF5),
    surfaceVariant = Color(0xFF18213A),
    onSurfaceVariant = Color(0xFF9AA6BD),
    outline = Color(0xFF2A3550),
)

/** Amber for warnings (P2, incomplete coverage); Material 3 has no warning role. */
val WarningLight = Color(0xFF99600A)
val WarningDark = Color(0xFFF5BF62)

@Composable
fun ArchGuardTheme(dark: Boolean = isSystemInDarkTheme(), content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = if (dark) Dark else Light, content = content)
}
