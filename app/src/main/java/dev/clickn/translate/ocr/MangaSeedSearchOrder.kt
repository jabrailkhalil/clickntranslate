package dev.clickn.translate.ocr

import dev.clickn.translate.ocr.BubbleClusterer.IntRect

internal class MangaSeedSearchOrder private constructor(
    private val imageWidth: Int,
    private val sortedPixels: IntArray,
) {
    fun nearest(candidate: BooleanArray, roi: IntRect): Int? {
        val width = roi.width
        val height = roi.height
        require(width > 0 && height > 0 && width.toLong() * height == candidate.size.toLong())
        for (pixel in sortedPixels) {
            val y = pixel / imageWidth
            if (y < roi.top || y >= roi.bottom) continue
            val x = pixel % imageWidth
            if (x < roi.left || x >= roi.right) continue
            val local = (y - roi.top) * width + (x - roi.left)
            if (candidate[local]) return local
        }
        return null
    }

    companion object {
        fun prepare(
            imageWidth: Int,
            globalIndices: IntArray,
            distanceSquared: FloatArray,
            count: Int = globalIndices.size,
        ): MangaSeedSearchOrder {
            require(imageWidth > 0 && count >= 0 && count <= globalIndices.size && count <= distanceSquared.size)
            // Sort the nonnegative IEEE values, using the original index to break ties.
            val keys = LongArray(count) { index ->
                val distance = distanceSquared[index]
                require(distance >= 0f && distance.isFinite())
                (distance.toRawBits().toLong() shl 32) or index.toLong()
            }
            keys.sort()
            val sortedPixels = IntArray(count) { globalIndices[keys[it].toInt()] }
            return MangaSeedSearchOrder(imageWidth, sortedPixels)
        }
    }
}
