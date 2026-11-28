package dev.clickn.translate.ocr

import android.graphics.Rect
import dev.clickn.translate.ocr.BubbleClusterer.IntRect

/** Text and its location on the captured page, with the geometry used by redraw and selection. */
data class TextBlock(
    val text: String,
    val boundingBox: Rect,
    val confidence: Float = 1f,
    val recognizedLanguage: String? = null,
    val layoutOrientation: TextOrientation? = null,
    val sourceBoxes: List<Rect> = emptyList(),
    val bubbleGroupId: Int? = null,
    val regionId: Int? = null,
    val parentRegionId: Int? = null,
    val regionGranularity: TextRegionGranularity = TextRegionGranularity.UNKNOWN,
    val presentationRotationDegrees: Int = 0,
)

enum class TextRegionGranularity { UNKNOWN, LINE, PARAGRAPH, BUBBLE, FREE_TEXT }

private fun MutableList<Rect>.copyBoxes(block: TextBlock) {
    if (block.sourceBoxes.isEmpty()) add(Rect(block.boundingBox))
    else block.sourceBoxes.forEach { add(Rect(it)) }
}

internal fun TextBlock.sourceBoxesOrBoundingBox(): List<Rect> =
    buildList(maxOf(1, sourceBoxes.size)) { copyBoxes(this@sourceBoxesOrBoundingBox) }

internal fun mergeSourceBoxes(first: TextBlock, second: TextBlock): List<Rect> =
    buildList(maxOf(1, first.sourceBoxes.size) + maxOf(1, second.sourceBoxes.size)) {
        copyBoxes(first)
        copyBoxes(second)
    }

internal fun inferSourceLayoutOrientation(sourceBoxes: List<IntRect>, blockBounds: IntRect,
                                         ambiguousFallback: TextOrientation = TextOrientation.VERTICAL_RTL): TextOrientation {
    fun width(r: IntRect) = r.right.toLong() - r.left
    fun height(r: IntRect) = r.bottom.toLong() - r.top
    var vote = 0
    for (r in sourceBoxes) {
        val w = width(r).coerceAtLeast(1L)
        val h = height(r).coerceAtLeast(1L)
        when {
            h >= w * 1.2f -> vote++
            w >= h * 1.2f -> vote--
        }
    }
    if (vote != 0) return if (vote > 0) TextOrientation.VERTICAL_RTL else TextOrientation.HORIZONTAL_LTR
    val w = width(blockBounds)
    val h = height(blockBounds)
    return when {
        w >= h * 1.3f -> TextOrientation.HORIZONTAL_LTR
        h >= w * 1.3f -> TextOrientation.VERTICAL_RTL
        else -> ambiguousFallback
    }
}

internal fun TextBlock.withFallbackLayoutOrientation(fallback: TextOrientation): TextBlock =
    when (layoutOrientation) {
        null, TextOrientation.UNKNOWN -> copy(layoutOrientation = fallback)
        else -> this
    }
