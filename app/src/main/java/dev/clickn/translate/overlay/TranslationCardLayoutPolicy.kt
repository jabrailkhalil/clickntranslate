package dev.clickn.translate.overlay

import kotlin.math.roundToInt

internal data class TranslationCardSafeInsets(
    val left: Int = 0,
    val top: Int = 0,
    val right: Int = 0,
    val bottom: Int = 0,
)

internal data class TranslationCardLayoutSpec(
    val safeWidthPx: Int,
    val safeHeightPx: Int,
    val widthFraction: Float,
    val maxHeightFraction: Float,
) {
    fun shellWidthPx(): Int = (safeWidthPx * widthFraction).roundToInt().coerceAtLeast(1)

    fun cardHeightPx(shellVerticalPaddingPx: Int): Int {
        val shell = (safeHeightPx * maxHeightFraction).roundToInt()
        return (shell.toLong() - shellVerticalPaddingPx).coerceIn(1L, Int.MAX_VALUE.toLong()).toInt()
    }
}

internal fun translationCardLayoutSpec(
    screenWidthPx: Int,
    screenHeightPx: Int,
    safeInsets: TranslationCardSafeInsets = TranslationCardSafeInsets(),
): TranslationCardLayoutSpec {
    fun insetSize(size: Int, start: Int, end: Int): Int =
        (size.toLong() - start.coerceAtLeast(0) - end.coerceAtLeast(0)).coerceAtLeast(1).toInt()

    val width = insetSize(screenWidthPx, safeInsets.left, safeInsets.right)
    val height = insetSize(screenHeightPx, safeInsets.top, safeInsets.bottom)
    return if (width > height) {
        TranslationCardLayoutSpec(width, height, widthFraction = 0.78f, maxHeightFraction = 0.88f)
    } else {
        TranslationCardLayoutSpec(width, height, widthFraction = 0.88f, maxHeightFraction = 0.72f)
    }
}

internal fun translationCardAdaptiveHeightPx(naturalHeightPx: Int, maxHeightPx: Int): Int =
    minOf(naturalHeightPx, maxHeightPx).coerceAtLeast(1)
