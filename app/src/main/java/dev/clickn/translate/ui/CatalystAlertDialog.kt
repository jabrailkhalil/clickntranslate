package dev.clickn.translate.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.layout.wrapContentWidth
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.ColorScheme
import androidx.compose.material3.LocalContentColor
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ProvideTextStyle
import androidx.compose.material3.Surface
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import androidx.compose.ui.window.DialogWindowProvider
import dev.clickn.translate.overlay.FloatingMenuTourPalette

internal fun catalystDialogMaxHeightDp(screenHeightDp: Int): Float =
    (screenHeightDp.coerceAtLeast(0) * 0.85f).coerceAtMost(640f)

private fun ColorScheme.forAlert(): ColorScheme {
    val ink = FloatingMenuTourPalette.colors(background.luminance() < .5f)
    val fill = Color(ink.surface)
    val text = Color(ink.text)
    val edge = Color(ink.border)
    return copy(surface = fill, background = fill, primary = Color(ink.accent),
        onPrimary = Color(ink.actionText), onSurface = text, onBackground = text,
        onSurfaceVariant = Color(ink.secondaryText), outline = edge, outlineVariant = edge)
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
internal fun CatalystAlertDialog(
    onDismissRequest: () -> Unit,
    confirmButton: @Composable () -> Unit,
    modifier: Modifier = Modifier,
    dismissButton: (@Composable () -> Unit)? = null,
    icon: (@Composable () -> Unit)? = null,
    title: (@Composable () -> Unit)? = null,
    text: (@Composable () -> Unit)? = null,
    properties: DialogProperties = DialogProperties(usePlatformDefaultWidth = false),
    contentScrollable: Boolean = true,
) {
    val original = MaterialTheme.colorScheme
    val colors = remember(original) { original.forAlert() }
    val maxHeight = catalystDialogMaxHeightDp(LocalConfiguration.current.screenHeightDp).dp
    val surfaceModifier = Modifier.wrapContentWidth().padding(horizontal = 16.dp)
        .widthIn(max = 560.dp).fillMaxWidth().heightIn(max = maxHeight).then(modifier)
    Dialog(onDismissRequest, properties) {
        // Android can force white system icons over the dim layer of a floating
        // window. The standard scrim leaves them barely visible over a light page.
        val window = (LocalView.current.parent as? DialogWindowProvider)?.window
        if (window != null && original.background.luminance() > .5f) {
            DisposableEffect(window) {
                val oldDim = window.attributes.dimAmount
                window.setDimAmount(maxOf(oldDim, .54f))
                onDispose { window.setDimAmount(oldDim) }
            }
        }
        MaterialTheme(colorScheme = colors) {
            Surface(modifier = surfaceModifier, shape = RoundedCornerShape(8.dp), color = colors.surface,
                border = BorderStroke(1.dp, colors.outline), contentColor = colors.onSurface, shadowElevation = 8.dp) {
                Column {
                    if (icon != null) {
                        CompositionLocalProvider(LocalContentColor provides colors.primary) {
                            Box(Modifier.fillMaxWidth().padding(start = 24.dp, end = 24.dp, top = 24.dp),
                                contentAlignment = Alignment.Center) { icon() }
                        }
                    }
                    if (title != null) {
                        Box(Modifier.fillMaxWidth().padding(start = 24.dp, end = 24.dp,
                            top = if (icon == null) 24.dp else 16.dp, bottom = 16.dp)) {
                            ProvideTextStyle(MaterialTheme.typography.titleLarge.copy(fontWeight = FontWeight.SemiBold), title)
                        }
                    }
                    if (text != null) {
                        val body = Modifier.weight(1f, fill = false).fillMaxWidth().padding(horizontal = 24.dp)
                        val layout = if (contentScrollable) body.verticalScroll(rememberScrollState()) else body
                        Box(layout) {
                            CompositionLocalProvider(LocalContentColor provides colors.onSurfaceVariant) {
                                ProvideTextStyle(MaterialTheme.typography.bodyMedium, text)
                            }
                        }
                    }
                    FlowRow(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 12.dp),
                        horizontalArrangement = Arrangement.spacedBy(8.dp, Alignment.End),
                        verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        dismissButton?.invoke()
                        confirmButton()
                    }
                }
            }
        }
    }
}
