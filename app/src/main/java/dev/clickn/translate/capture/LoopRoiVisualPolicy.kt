package dev.clickn.translate.capture

import android.graphics.Bitmap
import android.graphics.Matrix
import kotlin.math.abs

internal data class LoopRoiVisualFingerprint(val contextId: Int, val roi: LoopTextRect,
                                            val luminance: ByteArray, val edges: ByteArray)

internal object LoopRoiVisualFingerprintFactory {
    private const val width = 96
    private const val height = 48

    fun create(bitmap: Bitmap, roi: LoopTextRect, contextId: Int): LoopRoiVisualFingerprint? {
        if (bitmap.isRecycled || roi.left !in 0 until bitmap.width || roi.top !in 0 until bitmap.height ||
            roi.right !in roi.left + 1..bitmap.width || roi.bottom !in roi.top + 1..bitmap.height) return null
        val w = roi.right - roi.left
        val h = roi.bottom - roi.top
        val scale = Matrix().apply { setScale(width.toFloat() / w, height.toFloat() / h) }
        // A single filtered crop and scale avoids retaining a second full-size region in each capture cycle.
        val sample = Bitmap.createBitmap(bitmap, roi.left, roi.top, w, h, scale, true)
        val pixels = IntArray(width * height)
        try {
            val readable = if (sample.config == Bitmap.Config.HARDWARE) sample.copy(Bitmap.Config.ARGB_8888, false) else sample
            try { readable.getPixels(pixels, 0, width, 0, 0, width, height) }
            finally { if (readable !== sample) readable.recycle() }
        } finally { if (sample !== bitmap) sample.recycle() }
        val luma = ByteArray(pixels.size) {
            val p = pixels[it]
            ((77 * (p ushr 16 and 255) + 150 * (p ushr 8 and 255) + 29 * (p and 255)) ushr 8).toByte()
        }
        val edge = ByteArray(pixels.size)
        fun contrast(a: Int, b: Int) = abs((luma[a].toInt() and 255) - (luma[b].toInt() and 255))
        for (row in 1 until height - 1) {
            for (i in row * width + 1 until (row + 1) * width - 1) {
                edge[i] = ((contrast(i - 1, i + 1) + contrast(i - width, i + width)) / 2).toByte()
            }
        }
        return LoopRoiVisualFingerprint(contextId, roi, luma, edge)
    }
}

internal object LoopRoiVisualPolicy {
    fun similarity(previous: LoopRoiVisualFingerprint, current: LoopRoiVisualFingerprint): Float {
        if (previous.contextId != current.contextId || previous.roi != current.roi) return 0f
        val base = LoopFrameChangePolicy.similarity(previous.luminance, current.luminance)
        val a = previous.edges
        val b = current.edges
        if (a.isEmpty() || a.size != b.size) return .35f * base
        var sum = 0L
        var changed = 0
        for (i in a.indices) {
            val delta = abs((a[i].toInt() and 255) - (b[i].toInt() and 255))
            sum += delta
            if (delta >= 24) changed++
        }
        val mean = 1f - sum / (255f * a.size)
        val local = (1f - 12f * (changed.toFloat() / a.size)).coerceIn(0f, 1f)
        return (.35f * base + .65f * minOf(mean, local)).coerceIn(0f, 1f)
    }
}
