package dev.clickn.translate.ocr

import dev.clickn.translate.data.PaddleDetectionProfile
import kotlin.math.roundToInt

internal data class PaddleDetectionResizePlan(
    val sourceWidth: Int,
    val sourceHeight: Int,
    val targetWidth: Int,
    val targetHeight: Int,
) {
    val scaleX get() = sourceWidth.toFloat() / targetWidth
    val scaleY get() = sourceHeight.toFloat() / targetHeight
    val inputPixels: Long get() = targetWidth.toLong() * targetHeight
    val resized get() = targetWidth != sourceWidth || targetHeight != sourceHeight
}

internal data class PaddleDetectionOutputScale(val x: Float, val y: Float)

internal object PaddleDetectionSizing {
    private const val STRIDE = 32

    fun plan(
        sourceWidth: Int,
        sourceHeight: Int,
        profile: PaddleDetectionProfile,
        maxSideOverride: Int? = null,
    ): PaddleDetectionResizePlan {
        val limit = maxSideOverride ?: profile.maxSideLen
        require(limit >= STRIDE && limit % STRIDE == 0) { "Detection limit must be a positive multiple of $STRIDE" }
        val width = sourceWidth.coerceAtLeast(1)
        val height = sourceHeight.coerceAtLeast(1)
        val scale = (limit.toFloat() / maxOf(width, height)).coerceAtMost(1f)
        fun aligned(edge: Int): Int {
            val nearestPixel = (edge * scale).roundToInt().toLong()
            val cells = ((nearestPixel + STRIDE / 2) / STRIDE).coerceIn(1, (limit / STRIDE).toLong())
            return cells.toInt() * STRIDE
        }
        return PaddleDetectionResizePlan(width, height, aligned(width), aligned(height))
    }

    fun outputScale(sourceWidth: Int, sourceHeight: Int, outputWidth: Int, outputHeight: Int): PaddleDetectionOutputScale {
        fun ratio(original: Int, result: Int) = maxOf(1, original).toFloat() / maxOf(1, result)
        return PaddleDetectionOutputScale(ratio(sourceWidth, outputWidth), ratio(sourceHeight, outputHeight))
    }
}
