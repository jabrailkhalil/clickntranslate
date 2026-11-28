package dev.clickn.translate.gallery

import dev.clickn.translate.data.BorderStyle
import dev.clickn.translate.data.OverlayPlacement
import dev.clickn.translate.data.OverlayStyleMode
import dev.clickn.translate.data.OverlayTheme
import dev.clickn.translate.data.RenderMode
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.builtInOverlayPalette
import dev.clickn.translate.ocr.TextOrientation
import dev.clickn.translate.ocr.TranslationOutputOrientationPolicy
import kotlin.math.roundToInt

internal enum class GalleryExportRenderMode { FIXED_BLOCKS, ADAPTIVE_BLOCKS, UNSUPPORTED_FLOATING }
internal data class GalleryExportPalette(
    val backgroundColor: Int, val foregroundColor: Int, val borderColor: Int,
    val borderWidthPx: Int, val borderStyle: BorderStyle,
)

internal fun galleryExportRenderMode(renderMode: RenderMode, overlayStyleMode: OverlayStyleMode): GalleryExportRenderMode {
    if (renderMode == RenderMode.FLOATING_WINDOW) return GalleryExportRenderMode.UNSUPPORTED_FLOATING
    return if (overlayStyleMode == OverlayStyleMode.ADAPTIVE) GalleryExportRenderMode.ADAPTIVE_BLOCKS
        else GalleryExportRenderMode.FIXED_BLOCKS
}

internal fun galleryExportRenderMode(settings: Settings): GalleryExportRenderMode =
    galleryExportRenderMode(settings.renderMode, settings.overlayStyleMode)

// Floating text and rendered pages share the same completed-task requirement.
@Suppress("UNUSED_PARAMETER")
internal fun galleryCanExport(status: GalleryTaskStatus, successCount: Int, renderMode: GalleryExportRenderMode): Boolean =
    galleryCanExport(status, successCount)

internal fun galleryExportOrientation(settings: Settings, storedOrientation: String?): TextOrientation {
    val saved = TextOrientation.entries.firstOrNull { it.name == storedOrientation } ?: TextOrientation.UNKNOWN
    return TranslationOutputOrientationPolicy.resolve(saved, settings.translationOutputFollowRecognition,
        settings.translationOutputLayout, settings.translationOutputDirection)
}

internal fun TextOrientation.isGalleryVertical() = this == TextOrientation.VERTICAL_LTR || this == TextOrientation.VERTICAL_RTL
internal fun galleryExportPlacement(requested: OverlayPlacement, orientation: TextOrientation) =
    if (orientation.isGalleryVertical()) OverlayPlacement.OVERLAP else requested

internal fun galleryColorWithMultipliedAlpha(color: Int, multiplier: Float): Int {
    val opacity = if (multiplier.isNaN()) 1f else multiplier.coerceIn(0f, 1f)
    val alpha = ((color ushr 24) * opacity).roundToInt()
    return (alpha shl 24) or (color and 0xffffff)
}

internal fun galleryExportPalette(settings: Settings, density: Float, renderScale: Float): GalleryExportPalette {
    val scale = renderScale.takeIf { it.isFinite() && it > 0 } ?: 1f
    val dp = density.takeIf { it.isFinite() && it > 0 } ?: 1f
    val theme = settings.overlayTheme
    val base = when (theme) {
        OverlayTheme.CUSTOM -> GalleryExportPalette(settings.customBgColor, settings.customFgColor, settings.customBorderColor,
            (settings.customBorderWidth.coerceAtLeast(0) * dp * scale).roundToInt(), settings.customBorderStyle)
        OverlayTheme.CLASSIC_DARK -> requireNotNull(builtInOverlayPalette(theme)).let {
            GalleryExportPalette(it.background, it.foreground, 0, 0, BorderStyle.SOLID)
        }
        OverlayTheme.AMBER_GOLD -> GalleryExportPalette(0xF0241608.toInt(), 0xFFFFD27F.toInt(), 0xFFB8860B.toInt(),
            (2f * scale).roundToInt().coerceAtLeast(1), BorderStyle.SOLID)
        OverlayTheme.PAPER_LIGHT -> GalleryExportPalette(0xF0F5EFE0.toInt(), 0xFF3E2A1F.toInt(), 0xFFB68850.toInt(),
            scale.roundToInt().coerceAtLeast(1), BorderStyle.SOLID)
        OverlayTheme.FROST_GLASS -> GalleryExportPalette(0xCC1E293B.toInt(), 0xFFE0F2FE.toInt(), 0xFF60A5FA.toInt(),
            scale.roundToInt().coerceAtLeast(1), BorderStyle.SOLID)
    }
    fun alpha(color: Int) = galleryColorWithMultipliedAlpha(color, settings.overlayAlpha)
    return base.copy(backgroundColor = alpha(base.backgroundColor), foregroundColor = alpha(base.foregroundColor),
        borderColor = alpha(base.borderColor))
}
