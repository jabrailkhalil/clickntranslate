package dev.clickn.translate.ocr

import android.graphics.Rect
import dev.clickn.translate.ocr.BubbleClusterer.IntRect

// OCR rectangles use pixel edges. The far edge of one coordinate system is zero in the other.
private fun mirrorEdge(edge: Int, extent: Int): Int {
    val end = extent.coerceAtLeast(0)
    return end - edge.coerceIn(0, end)
}

internal fun mapIntRectFromRotated180(rect: IntRect, imageW: Int, imageH: Int): IntRect =
    IntRect(
        left = mirrorEdge(rect.right, imageW), top = mirrorEdge(rect.bottom, imageH),
        right = mirrorEdge(rect.left, imageW), bottom = mirrorEdge(rect.top, imageH),
    )

internal fun mapRectFromRotated180(rect: Rect, imageW: Int, imageH: Int): Rect = Rect(
    mirrorEdge(rect.right, imageW), mirrorEdge(rect.bottom, imageH),
    mirrorEdge(rect.left, imageW), mirrorEdge(rect.top, imageH),
)

internal fun mapBlocksFromRotated180(blocks: List<TextBlock>, imageW: Int, imageH: Int): List<TextBlock> {
    fun rotate(box: Rect) = mapRectFromRotated180(box, imageW, imageH)
    return blocks.map { it.copy(boundingBox = rotate(it.boundingBox), sourceBoxes = it.sourceBoxes.map(::rotate)) }
}
