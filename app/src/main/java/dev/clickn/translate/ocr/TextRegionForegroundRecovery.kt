package dev.clickn.translate.ocr

import kotlin.math.abs

internal object TextRegionForegroundRecovery {
    enum class Reason { FLAT_BACKGROUND, BACKGROUND_NOT_FLAT, INSUFFICIENT_SAMPLES }

    data class Result(val mask: BooleanArray, val addedPixels: Int, val reason: Reason)

    fun recover(
        width: Int,
        height: Int,
        argb: IntArray,
        knownForeground: BooleanArray,
        textRegion: BooleanArray,
        backgroundSamples: IntArray,
        flatRepair: Boolean,
    ): Result {
        require(width > 0 && height > 0 && width.toLong() * height == argb.size.toLong())
        require(knownForeground.size == argb.size && textRegion.size == argb.size)
        if (!flatRepair) return Result(knownForeground, 0, Reason.BACKGROUND_NOT_FLAT)
        if (backgroundSamples.size < 16) return Result(knownForeground, 0, Reason.INSUFFICIENT_SAMPLES)

        val histogram = IntArray(3 * 256)
        for (color in backgroundSamples) {
            histogram[color ushr 16 and 255]++
            histogram[256 + (color ushr 8 and 255)]++
            histogram[512 + (color and 255)]++
        }
        fun rank(offset: Int, index: Int): Int {
            var remaining = index
            for (level in 0 until 255) {
                remaining -= histogram[offset + level]
                if (remaining < 0) return level
            }
            return 255
        }
        val middle = backgroundSamples.size / 2
        val red = rank(0, middle)
        val green = rank(256, middle)
        val blue = rank(512, middle)
        fun distance(color: Int): Int = maxOf(abs((color ushr 16 and 255) - red),
            abs((color ushr 8 and 255) - green), abs((color and 255) - blue))
        histogram.fill(0, 0, 256)
        for (color in backgroundSamples) histogram[distance(color)]++
        val spread = rank(0, (backgroundSamples.size * .9f).toInt())
        if (spread > 20) return Result(knownForeground, 0, Reason.BACKGROUND_NOT_FLAT)
        val cutoff = maxOf(20, spread * 2)

        val ink = BooleanArray(argb.size) { distance(argb[it]) > cutoff }
        val result = knownForeground.copyOf()
        var added = 0
        // A stroke may leave the region and re-enter at another pixel. Its seed must lie inside.
        var component = IntArray(minOf(64, argb.size))
        for (start in ink.indices) {
            if (!ink[start] || !textRegion[start]) continue
            ink[start] = false
            component[0] = start
            var count = 1
            var cursor = 0
            var staysInside = true
            var touchesSeed = false
            while (cursor < count) {
                val index = component[cursor++]
                if (knownForeground[index] && textRegion[index]) touchesSeed = true
                if (!textRegion[index]) staysInside = false
                val x = index % width
                val y = index / width
                for (row in maxOf(0, y - 1)..minOf(height - 1, y + 1)) {
                    val offset = row * width
                    for (column in maxOf(0, x - 1)..minOf(width - 1, x + 1)) {
                        val neighbor = offset + column
                        if (!ink[neighbor]) continue
                        ink[neighbor] = false
                        if (count == component.size) {
                            component = component.copyOf(minOf(2L * count, argb.size.toLong()).toInt())
                        }
                        component[count++] = neighbor
                    }
                }
            }
            if (staysInside || touchesSeed) {
                for (i in 0 until count) {
                    val pixel = component[i]
                    if (!result[pixel] && textRegion[pixel]) {
                        result[pixel] = true
                        added++
                    }
                }
            }
        }
        return Result(result, added, Reason.FLAT_BACKGROUND)
    }
}
