package dev.clickn.translate.ocr

import kotlin.math.abs
import kotlin.math.ceil
import kotlin.math.roundToInt
import kotlin.math.sqrt

internal object TextForegroundMaskCompleter {
    data class Result(val mask: BooleanArray, val addedPixels: Int)

    fun complete(
        width: Int,
        height: Int,
        argb: IntArray,
        strongMask: BooleanArray,
        supportMask: BooleanArray,
        backgroundSamples: IntArray,
    ): Result {
        require(width > 0 && height > 0 && width.toLong() * height == argb.size.toLong())
        require(strongMask.size == argb.size && supportMask.size == argb.size)
        val result = strongMask.copyOf()
        if (backgroundSamples.size < 16) return Result(result, 0)

        var left = width
        var right = 0
        var top = height
        var bottom = 0
        var support = 0
        var seeds = 0
        val histogram = IntArray(768)
        for (y in 0 until height) {
            val row = y * width
            for (x in 0 until width) {
                val i = row + x
                if (!supportMask[i]) continue
                support++
                left = minOf(left, x)
                right = maxOf(right, x + 1)
                top = minOf(top, y)
                bottom = maxOf(bottom, y + 1)
                if (strongMask[i]) {
                    record(histogram, argb[i])
                    seeds++
                }
            }
        }
        if (seeds < 4 || seeds == support) return Result(result, 0)
        val ink = median(histogram, seeds)
        histogram.fill(0)
        for (color in backgroundSamples) record(histogram, color)
        val paper = median(histogram, backgroundSamples.size)
        val baseLuma = luma(paper)
        val inkLuma = luma(ink) - baseLuma
        val separation = sqrt(rgbDistanceSquared(paper, ink).toDouble())
        if (abs(inkLuma) < 18 || separation < 28) return Result(result, 0)

        val weakLuma = maxOf(8, (abs(inkLuma) * .10).roundToInt())
        val weakChroma = maxOf(20, (separation * .10).roundToInt())
        val outlineChroma = maxOf(28, (separation * .12).roundToInt())
        val spanX = right - left
        val spanY = bottom - top
        val shortSide = minOf(spanX, spanY)
        val near = (shortSide * .18f).roundToInt().coerceIn(1, 16)
        val outline = ceil(shortSide * .06).toInt().coerceIn(1, 4)
        val distances = ByteArray(spanX * spanY)
        val candidates = BooleanArray(distances.size)
        val queue = IntArray(distances.size)
        var tail = 0
        // Store distances offset by one. Zero means the pixel has no path back to a seed.
        for (y in 0 until spanY) {
            val row = (y + top) * width + left
            for (x in 0 until spanX) {
                val i = row + x
                if (!supportMask[i]) continue
                val p = y * spanX + x
                if (strongMask[i]) {
                    distances[p] = 1
                    queue[tail++] = p
                }
                val light = luma(argb[i]) - baseLuma
                val signed = if (inkLuma < 0) -light else light
                candidates[p] = signed >= weakLuma && rgbDistanceSquared(argb[i], paper) >= weakChroma * weakChroma
            }
        }
        var head = 0
        while (head < tail) {
            val p = queue[head++]
            val distance = distances[p].toInt()
            if (distance > near) break
            val x = p % spanX
            val y = p / spanX
            for (cy in maxOf(0, y - 1)..minOf(y + 1, spanY - 1)) {
                val sourceRow = (cy + top) * width + left
                for (cx in maxOf(0, x - 1)..minOf(x + 1, spanX - 1)) {
                    val neighbor = cy * spanX + cx
                    if (distances[neighbor].toInt() != 0 || !supportMask[sourceRow + cx]) continue
                    distances[neighbor] = (distance + 1).toByte()
                    queue[tail++] = neighbor
                }
            }
        }

        var added = 0
        val detachedAreaLimit = maxOf(12, ceil(.20 * support).toInt())
        for (start in candidates.indices) {
            if (!candidates[start]) continue
            candidates[start] = false
            queue[0] = start
            head = 0
            tail = 1
            var xMin = spanX
            var xMax = 0
            var yMin = spanY
            var yMax = 0
            var nearest = Int.MAX_VALUE
            while (head < tail) {
                val p = queue[head++]
                val x = p % spanX
                val y = p / spanX
                xMin = minOf(xMin, x)
                xMax = maxOf(xMax, x)
                yMin = minOf(yMin, y)
                yMax = maxOf(yMax, y)
                val distance = distances[p].toInt()
                if (distance != 0) nearest = minOf(nearest, distance - 1)
                for (cy in maxOf(0, y - 1)..minOf(spanY - 1, y + 1)) {
                    for (cx in maxOf(0, x - 1)..minOf(spanX - 1, x + 1)) {
                        val neighbor = cy * spanX + cx
                        if (!candidates[neighbor]) continue
                        candidates[neighbor] = false
                        queue[tail++] = neighbor
                    }
                }
            }
            val w = xMax - xMin + 1
            val h = yMax - yMin + 1
            val longest = maxOf(w, h)
            val line = longest >= 6 * minOf(w, h) && longest >= .72 * maxOf(spanX, spanY)
            if (nearest > near || (nearest > 1 && (tail > detachedAreaLimit || line))) continue
            for (j in 0 until tail) {
                val p = queue[j]
                val i = (p / spanX + top) * width + p % spanX + left
                if (!result[i]) {
                    result[i] = true
                    added++
                }
            }
        }
        val outlineNeighborhood = BinarySquareDilation.dilate(result, width, height, outline)
        for (y in top until bottom) {
            val row = y * width
            for (x in left until right) {
                val i = row + x
                if (!supportMask[i] || result[i] || !outlineNeighborhood[i]) continue
                if (abs(luma(argb[i]) - baseLuma) >= 10 && rgbDistanceSquared(argb[i], paper) >= outlineChroma * outlineChroma) {
                    result[i] = true
                    added++
                }
            }
        }
        return Result(result, added)
    }

    private fun record(histogram: IntArray, rgb: Int) {
        histogram[rgb ushr 16 and 255]++
        histogram[256 + (rgb ushr 8 and 255)]++
        histogram[512 + (rgb and 255)]++
    }

    private fun median(histogram: IntArray, count: Int): Int {
        fun channel(offset: Int): Int {
            var rank = count / 2
            for (v in 0 until 255) {
                rank -= histogram[offset + v]
                if (rank < 0) return v
            }
            return 255
        }
        return (channel(0) shl 16) or (channel(256) shl 8) or channel(512)
    }

    private fun luma(rgb: Int) = (299 * (rgb ushr 16 and 255) + 587 * (rgb ushr 8 and 255) + 114 * (rgb and 255)) / 1000

    private fun rgbDistanceSquared(a: Int, b: Int): Int {
        val r = (a ushr 16 and 255) - (b ushr 16 and 255)
        val g = (a ushr 8 and 255) - (b ushr 8 and 255)
        val blue = (a and 255) - (b and 255)
        return r * r + g * g + blue * blue
    }
}
