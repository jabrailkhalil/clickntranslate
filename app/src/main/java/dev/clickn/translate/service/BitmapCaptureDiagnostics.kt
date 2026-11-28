package dev.clickn.translate.service

import android.graphics.Bitmap
import java.util.Locale

internal data class BitmapFrameStats(
    val sampleCount: Int, val transparentCount: Int, val darkCount: Int, val minLuma: Int,
    val maxLuma: Int, val avgLuma: Float, val blankLike: Boolean,
) {
    val transparentRatio = fraction(transparentCount, sampleCount)
    val darkRatio = fraction(darkCount, sampleCount - transparentCount)
    fun toDiagString(): String = String.format(Locale.US,
        "samples=%d transparent=%.3f dark=%.3f luma=%.1f range=%d..%d blankLike=%s",
        sampleCount, transparentRatio, darkRatio, avgLuma, minLuma, maxLuma, blankLike)
}

private fun fraction(value: Int, total: Int): Float = if (total == 0) 0f else value.toFloat() / total

private class FrameMeasurements {
    private var count = 0
    private var clear = 0
    private var dark = 0
    private var low = 255
    private var high = 0
    private var sum = 0L

    fun pixel(argb: Int) {
        val luma = ((argb ushr 16 and 255) * 299 + (argb ushr 8 and 255) * 587 + (argb and 255) * 114 + 500) / 1000
        if (argb ushr 24 < 8) clear++ else if (luma <= 8) dark++
        low = minOf(low, luma)
        high = maxOf(high, luma)
        sum += luma
        count++
    }

    fun result() = BitmapFrameStats(count, clear, dark, if (count == 0) 0 else low, high,
        if (count == 0) 0f else sum.toFloat() / count,
        count == 0 || fraction(clear, count) >= 0.98f || fraction(dark, count - clear) >= 0.98f)
}

internal fun classifyBitmapFrameSamples(argbSamples: List<Int>): BitmapFrameStats {
    val measurements = FrameMeasurements()
    for (pixel in argbSamples) measurements.pixel(pixel)
    return measurements.result()
}

internal fun sampleBitmapFrameStats(bitmap: Bitmap, gridSize: Int = 24): BitmapFrameStats {
    val measurements = FrameMeasurements()
    val w = bitmap.width
    val h = bitmap.height
    if (w < 1 || h < 1) return measurements.result()
    val cols = gridSize.coerceIn(1, w)
    val rows = gridSize.coerceIn(1, h)
    fun at(i: Int, size: Int, samples: Int) = if (samples == 1) 0 else (i.toLong() * (size - 1) / (samples - 1)).toInt()
    val x = IntArray(cols) { at(it, w, cols) }
    val buffer = if (w <= 8192 && w.toLong() <= cols * 128L) IntArray(w) else null
    repeat(rows) {
        val y = at(it, h, rows)
        if (buffer == null) {
            for (col in x) measurements.pixel(bitmap.getPixel(col, y))
        } else {
            bitmap.getPixels(buffer, 0, w, 0, y, w, 1)
            for (col in x) measurements.pixel(buffer[col])
        }
    }
    return measurements.result()
}
