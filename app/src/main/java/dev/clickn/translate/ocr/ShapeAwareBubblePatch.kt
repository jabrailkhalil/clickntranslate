package dev.clickn.translate.ocr

import dev.clickn.translate.ocr.BubbleClusterer.IntRect
import kotlin.math.ceil
import kotlin.math.floor

internal data class ShapeAwareBubblePatch(
    val modelBubbleIndex: Int?,
    val bounds: IntRect,
    val pixels: IntArray,
    val coordinateScale: Float,
    val blockIndices: List<Int>,
    val role: Role = Role.SHAPE_TRANSLATION,
) {
    enum class Role { SHAPE_TRANSLATION, TEXT_BACKGROUND }

    init {
        require(bounds.width > 0 && bounds.height > 0 && bounds.width.toLong() * bounds.height == pixels.size.toLong())
        require(coordinateScale > 0f && blockIndices.isNotEmpty())
        require(role == Role.TEXT_BACKGROUND || modelBubbleIndex != null)
    }

    val replacesBlockViews: Boolean get() = role == Role.SHAPE_TRANSLATION
    fun displayBounds(): IntRect = scaledPatchBounds(bounds, coordinateScale)
}

internal object ShapeAwareBubblePatchComposer {
    fun composeBackground(
        imageWidth: Int,
        imageHeight: Int,
        repairedPixels: IntArray,
        repairedMask: BooleanArray,
        modelMask: BubbleSegmentationPostprocessor.InstanceMask,
    ): IntArray {
        require(imageWidth > 0 && imageHeight > 0)
        require(imageWidth.toLong() * imageHeight == repairedPixels.size.toLong() && repairedPixels.size == repairedMask.size)
        val patch = IntArray(modelMask.pixels.size)
        val left = maxOf(0, modelMask.left)
        val top = maxOf(0, modelMask.top)
        val right = minOf(imageWidth, modelMask.right)
        val bottom = minOf(imageHeight, modelMask.bottom)
        if (left >= right || top >= bottom) return patch
        for (y in top until bottom) {
            var local = (y - modelMask.top) * modelMask.width + (left - modelMask.left)
            var source = y * imageWidth + left
            val end = source + (right - left)
            while (source < end) {
                if (modelMask.pixels[local] && repairedMask[source]) patch[local] = repairedPixels[source]
                local++
                source++
            }
        }
        return patch
    }
}

internal fun scaledPatchBounds(bounds: IntRect, coordinateScale: Float): IntRect {
    require(coordinateScale > 0f && bounds.width > 0 && bounds.height > 0)
    val left = floor(bounds.left / coordinateScale).toInt()
    val top = floor(bounds.top / coordinateScale).toInt()
    val right = maxOf(left + 1, ceil(bounds.right / coordinateScale).toInt())
    val bottom = maxOf(top + 1, ceil(bounds.bottom / coordinateScale).toInt())
    return IntRect(left, top, right, bottom)
}
