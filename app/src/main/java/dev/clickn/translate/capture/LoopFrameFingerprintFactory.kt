package dev.clickn.translate.capture

import android.graphics.Bitmap
import android.graphics.Rect

internal object LoopFrameFingerprintFactory {
    private const val GRID = 96
    private const val FNV_PRIME = 0x100000001b3L

    fun createObservation(bitmap: Bitmap, contextId: Int, excludedRects: List<Rect>): SettledPageFrame {
        val exclusions = excludedRects.map { OverlayCaptureRect(it.left, it.top, it.right, it.bottom) }
        return SettledPageFrame(
            bitmap.width, bitmap.height, contextId,
            sample(bitmap, null), SettledPageVisualPolicy.visibility(bitmap.width, bitmap.height, GRID, exclusions),
        )
    }

    fun create(bitmap: Bitmap, contextId: Int, excludedRect: Rect? = null): LoopFrameFingerprint {
        val bounds = excludedRect?.takeUnless { it.isEmpty }?.let { exclusion ->
            Rect(0, 0, bitmap.width, bitmap.height).takeIf { it.intersect(exclusion) }
        }
        return LoopFrameFingerprint(bitmap.width, bitmap.height, contextId, contentHash(bitmap, bounds), sample(bitmap, bounds))
    }

    private fun mix(hash: Long, argb: Int): Long = (hash xor (argb.toLong() and 0xffffffffL)) * FNV_PRIME

    private fun contentHash(bitmap: Bitmap, exclusion: Rect?): Long {
        val width = bitmap.width
        val height = bitmap.height
        val stripHeight = minOf(32, height)
        val strip = IntArray(width * stripHeight)
        var hash = mix(mix(0xcbf29ce484222325uL.toLong(), width), height)
        for (start in 0 until height step stripHeight) {
            val rows = minOf(height - start, stripHeight)
            bitmap.getPixels(strip, 0, width, 0, start, width, rows)
            if (exclusion != null) {
                for (y in maxOf(start, exclusion.top) until minOf(start + rows, exclusion.bottom)) {
                    val row = (y - start) * width
                    strip.fill(0, row + exclusion.left, row + exclusion.right)
                }
            }
            for (i in 0 until rows * width) hash = mix(hash, strip[i])
        }
        return hash
    }

    private fun sample(source: Bitmap, exclusion: Rect?): ByteArray {
        val buffer = IntArray(GRID * GRID)
        val thumbnail = Bitmap.createScaledBitmap(source, GRID, GRID, true)
        try {
            thumbnail.getPixels(buffer, 0, GRID, 0, 0, GRID, GRID)
        } finally {
            if (thumbnail !== source) thumbnail.recycle()
        }
        val luma = ByteArray(buffer.size) { index ->
            val p = buffer[index]
            val r = p ushr 16 and 255
            val g = p ushr 8 and 255
            val b = p and 255
            ((r * 77 + g * 150 + b * 29) ushr 8).toByte()
        }
        if (exclusion != null) {
            fun start(pixel: Int, size: Int) = (pixel.toLong() * GRID / size).toInt()
            fun end(pixel: Int, size: Int) = ((pixel.toLong() * GRID + size - 1) / size).toInt()
            val left = start(exclusion.left, source.width)
            val right = end(exclusion.right, source.width)
            for (row in start(exclusion.top, source.height) until end(exclusion.bottom, source.height)) {
                luma.fill(0, row * GRID + left, row * GRID + right)
            }
        }
        return luma
    }
}
