package dev.clickn.translate.ocr

import kotlin.math.roundToInt

internal object BubbleBackgroundStatistics {
    data class Estimate(
        val red: Int,
        val green: Int,
        val blue: Int,
        val luminance: Int,
        val lowLuminance: Int,
    )

    class Scratch {
        var samples = IntArray(0)
            private set

        // Four independent 8-bit histograms share one reusable allocation.
        private val histogram = IntArray(4 * 256)

        fun ensureSampleCapacity(required: Int) {
            if (required > samples.size) {
                val growth = samples.size.toLong() * 2
                samples = IntArray(maxOf(128, required, growth.coerceAtMost(Int.MAX_VALUE.toLong()).toInt()))
            }
        }

        fun estimate(count: Int, brightSampleStartRatio: Float, lowSampleRatio: Float): Estimate {
            require(count in 1..samples.size)
            val brightStart = (count * brightSampleStartRatio).roundToInt().coerceIn(0, count - 1)
            val lowRank = ((count - 1) * lowSampleRatio).roundToInt().coerceIn(0, count - 1)
            histogram.fill(0)
            for (i in 0 until count) {
                histogram[luminance(samples[i])]++
            }
            val low = atRank(0, lowRank)
            val cutoff = atRank(0, brightStart)
            var skipAtCutoff = brightStart
            for (level in 0 until cutoff) skipAtCutoff -= histogram[level]

            // A luminance tie straddling the percentile retains the original sample order.
            for (i in 0 until count) {
                val color = samples[i]
                val level = luminance(color)
                if (level < cutoff) continue
                if (level == cutoff && skipAtCutoff > 0) {
                    skipAtCutoff--
                    continue
                }
                histogram[256 + (color ushr 16 and 255)]++
                histogram[512 + (color ushr 8 and 255)]++
                histogram[768 + (color and 255)]++
            }
            val median = (count - brightStart) / 2
            val red = atRank(256, median)
            val green = atRank(512, median)
            val blue = atRank(768, median)
            return Estimate(red, green, blue, luminance(red, green, blue), low)
        }

        private fun atRank(offset: Int, rank: Int): Int {
            var remaining = rank
            for (channel in 0 until 255) {
                remaining -= histogram[offset + channel]
                if (remaining < 0) return channel
            }
            return 255
        }

        private fun luminance(color: Int) =
            luminance(color ushr 16 and 255, color ushr 8 and 255, color and 255)

        private fun luminance(red: Int, green: Int, blue: Int) =
            (299 * red + 587 * green + 114 * blue) / 1000
    }
}
