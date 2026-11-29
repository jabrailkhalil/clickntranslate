package dev.clickn.translate.capture

import android.graphics.Bitmap

/** The reference is the previous frame, including frames that were skipped. */
class FrameDeduper(private val threshold: Int = 6) {
    private var previous: Long? = null

    fun shouldSkip(bitmap: Bitmap): Boolean {
        val sample = Bitmap.createScaledBitmap(bitmap, 9, 8, true)
        val colors = IntArray(9 * 8)
        try { sample.getPixels(colors, 0, 9, 0, 0, 9, 8) }
        finally { if (sample !== bitmap) sample.recycle() }
        return observe(signature(colors))
    }

    @Synchronized
    internal fun observe(signature: Long): Boolean {
        val last = previous
        previous = signature
        return last != null && java.lang.Long.bitCount(last xor signature) <= threshold
    }

    @Synchronized
    fun reset() { previous = null }

    internal companion object {
        fun signature(argb: IntArray): Long {
            require(argb.size == 72)
            fun luma(pixel: Int) = (299 * (pixel ushr 16 and 255) + 587 * (pixel ushr 8 and 255) +
                114 * (pixel and 255)) / 1000
            var bits = 0L
            for (row in 0 until 8) {
                val start = row * 9
                var left = luma(argb[start])
                for (index in start + 1..start + 8) {
                    val right = luma(argb[index])
                    bits = bits shl 1
                    if (left > right) bits = bits or 1L
                    left = right
                }
            }
            return bits
        }
    }
}
