package dev.clickn.translate.ocr

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.ColorMatrixColorFilter
import android.graphics.Paint
import dev.clickn.translate.data.PreprocessOptions

object BitmapPreprocessor {
    fun apply(src: Bitmap, opts: PreprocessOptions): Bitmap {
        val scaled = if (opts.upscale2x) {
            Bitmap.createScaledBitmap(src, src.width * 2, src.height * 2, true)
        } else src
        var result = scaled
        try {
            if (opts.invert) result = inverted(scaled)
            if (opts.binarize) {
                val ink = binary(result)
                if (result !== src && result !== scaled) result.recycle()
                result = ink
            }
            return result
        } catch (failure: Throwable) {
            if (result !== src && result !== scaled) result.recycle()
            result = src
            throw failure
        } finally {
            if (scaled !== src && scaled !== result) scaled.recycle()
        }
    }

    private val invertedChannels = floatArrayOf(
        -1f, 0f, 0f, 0f, 255f,
        0f, -1f, 0f, 0f, 255f,
        0f, 0f, -1f, 0f, 255f,
        0f, 0f, 0f, 1f, 0f,
    )

    private fun inverted(image: Bitmap): Bitmap {
        val out = Bitmap.createBitmap(image.width, image.height, Bitmap.Config.ARGB_8888)
        try {
            Canvas(out).drawBitmap(image, 0f, 0f, Paint().apply { colorFilter = ColorMatrixColorFilter(invertedChannels) })
            return out
        } catch (failure: Throwable) {
            out.recycle()
            throw failure
        }
    }

    private fun binary(image: Bitmap): Bitmap {
        val width = image.width
        val height = image.height
        val pixels = IntArray(width * height)
        image.getPixels(pixels, 0, width, 0, 0, width, height)
        val histogram = IntArray(256)
        for (index in pixels.indices) {
            val color = pixels[index]
            val luminance = (299 * (color ushr 16 and 255) +
                587 * (color ushr 8 and 255) + 114 * (color and 255)) / 1000
            pixels[index] = luminance
            histogram[luminance]++
        }
        val limit = otsuThreshold(histogram)
        for (index in pixels.indices) {
            pixels[index] = if (pixels[index] > limit) -1 else 0xff000000.toInt()
        }
        val out = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888)
        out.setPixels(pixels, 0, width, 0, 0, width, height)
        return out
    }

    /** Between-class variance. Equal maxima keep the earliest threshold. */
    internal fun otsuThreshold(histogram: IntArray): Int {
        val count = histogram.sum()
        val sum = histogram.indices.sumOf { value -> value.toLong() * histogram[value] }
        var belowCount = 0
        var belowSum = 0L
        var best = 0.0
        var split = 127
        for ((value, frequency) in histogram.withIndex()) {
            belowCount += frequency
            belowSum += value.toLong() * frequency
            val aboveCount = count - belowCount
            if (aboveCount == 0) break
            if (belowCount == 0) continue
            val difference = belowSum.toDouble() / belowCount - (sum - belowSum).toDouble() / aboveCount
            val variance = belowCount.toDouble() * aboveCount * difference * difference
            if (variance > best) {
                best = variance
                split = value
            }
        }
        return split
    }
}
