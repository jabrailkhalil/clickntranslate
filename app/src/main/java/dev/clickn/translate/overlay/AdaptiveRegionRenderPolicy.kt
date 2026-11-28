package dev.clickn.translate.overlay

import dev.clickn.translate.data.OverlayTextStyle
import dev.clickn.translate.ocr.TextRegionGranularity

internal enum class AdaptiveRegionBackgroundMode { ERASE_SOURCE, TRANSPARENT }

internal data class AdaptiveRegionRenderPlan(val backgroundMode: AdaptiveRegionBackgroundMode, val textStyle: OverlayTextStyle)

internal object AdaptiveRegionRenderPolicy {
    private const val WHITE = -1
    private const val BLACK = 0xFF000000.toInt()

    private val erase = AdaptiveRegionRenderPlan(AdaptiveRegionBackgroundMode.ERASE_SOURCE, OverlayTextStyle())
    private fun outlined(color: Int) = AdaptiveRegionRenderPlan(AdaptiveRegionBackgroundMode.TRANSPARENT,
        OverlayTextStyle(strokeColor = color, strokeEnabled = true))
    private val lightOutline = outlined(WHITE)
    private val darkOutline = outlined(BLACK)

    fun resolve(granularity: TextRegionGranularity, foregroundColor: Int, pixelMaskPatchPipelineEnabled: Boolean): AdaptiveRegionRenderPlan {
        if (granularity != TextRegionGranularity.FREE_TEXT && !pixelMaskPatchPipelineEnabled) return erase
        val whiteContrast = AdaptiveOverlayStylePolicy.contrastRatio(WHITE, foregroundColor)
        val blackContrast = AdaptiveOverlayStylePolicy.contrastRatio(BLACK, foregroundColor)
        return if (whiteContrast >= blackContrast) lightOutline else darkOutline
    }
}
