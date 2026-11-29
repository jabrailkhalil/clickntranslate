package dev.clickn.translate.ocr

import kotlin.math.abs
import kotlin.math.ceil

/** Split a tall connected detector component only if two independent thresholds agree on its columns. */
internal object PaddleTextColumnSplitPolicy {
    data class Partition(val members: List<IntArray>, val cuts: List<Float>)

    fun clearSeparator(luminance: IntArray): Boolean {
        if (luminance.isEmpty()) return false
        val counts = IntArray(256)
        for (sample in luminance) {
            if (sample !in counts.indices) return false
            counts[sample]++
        }
        var rank = luminance.size / 2
        var background = 0
        while (rank >= counts[background]) rank -= counts[background++]
        if (background in 33..223) return false
        var ink = 0
        for (i in counts.indices) if (abs(i - background) > 32) ink += counts[i]
        return ink <= luminance.size * .02f
    }

    private data class Column(val start: Int, val end: Int) {
        val width get() = end - start
    }

    private fun columns(counts: IntArray, minimum: Int): List<Column> {
        val result = mutableListOf<Column>()
        var start = -1
        for (x in 0..counts.size) {
            if (x < counts.size && counts[x] >= minimum) {
                if (start < 0) start = x
            } else if (start >= 0) {
                result.add(Column(start, x))
                start = -1
            }
        }
        return result
    }

    fun split(
        map: Array<FloatArray>,
        members: IntArray,
        threshold: Float,
        cutIsClear: (x: Float, top: Int, bottom: Int) -> Boolean,
    ): Partition? {
        if (members.size !in 32..262144 || threshold !in 0f..1f) return null
        val stride = map.firstOrNull()?.size ?: return null
        if (stride == 0 || map.any { it.size != stride }) return null

        var left = stride
        var right = -1
        var top = map.size
        var bottom = -1
        val scores = FloatArray(members.size)
        for (i in members.indices) {
            val point = members[i]
            val row = point / stride
            if (point < 0 || row >= map.size) return null
            val x = point % stride
            val score = map[row][x]
            if (!score.isFinite()) return null
            scores[i] = score
            left = minOf(left, x)
            right = maxOf(right, x)
            top = minOf(top, row)
            bottom = maxOf(bottom, row)
        }
        val width = right - left + 1
        val height = bottom - top + 1
        if (width < 7 || height < width * 1.3f) return null
        scores.sort()
        val range = scores[3 * scores.size / 4] - threshold
        if (range < .25f) return null
        val looseThreshold = threshold + range * .35f
        val strictThreshold = threshold + range * .55f
        val loose = IntArray(width)
        val strict = IntArray(width)
        val topByX = IntArray(width) { bottom }
        val bottomByX = IntArray(width) { top }
        for (point in members) {
            val x = point % stride
            val y = point / stride
            val score = map[y][x]
            if (score < looseThreshold) continue
            val offset = x - left
            loose[offset]++
            if (score >= strictThreshold) strict[offset]++
            topByX[offset] = minOf(topByX[offset], y)
            bottomByX[offset] = maxOf(bottomByX[offset], y)
        }
        val minimum = maxOf(3, ceil(height * .18f).toInt())
        val bands = columns(loose, minimum)
        val cores = columns(strict, minimum)
        if (bands.size !in 2..6 || bands.size != cores.size) return null
        val narrowest = bands.minOf { it.width }
        if (narrowest < 3 || bands.maxOf { it.width } > narrowest * 2.2f) return null

        var supported = 0
        var previousTop = 0
        var previousBottom = 0
        for ((i, band) in bands.withIndex()) {
            val stable = minOf(band.end, cores[i].end) - maxOf(band.start, cores[i].start)
            if (stable < band.width * .65f) return null
            var first = bottom
            var last = top
            for (x in band.start until band.end) {
                supported += loose[x]
                first = minOf(first, topByX[x])
                last = maxOf(last, bottomByX[x])
            }
            val length = last - first + 1
            if (length < band.width * 2.2f) return null
            if (i > 0) {
                val common = minOf(last, previousBottom) - maxOf(first, previousTop) + 1
                if (common < minOf(length, previousBottom - previousTop + 1) * .4f) return null
            }
            previousTop = first
            previousBottom = last
        }
        if (supported < loose.sum() * .85f) return null

        val cuts = mutableListOf<Float>()
        for (i in 1 until bands.size) {
            val a = bands[i - 1]
            val b = bands[i]
            if (b.start - a.end < maxOf(1f, minOf(a.width, b.width) * .18f)) return null
            val gap = a.end until b.start
            val valley = gap.minOf { loose[it] }
            if (valley > height * .08f) return null
            val midpoint = (a.end + b.start - 1) / 2f
            val separator = gap.asSequence().filter { loose[it] <= valley + 1 }.minBy { abs(it - midpoint) }
            val cut = separator + left + .5f
            if (!cutIsClear(cut, top, bottom + 1)) return null
            cuts.add(cut)
        }
        // Fill exactly-sized primitive arrays while retaining detector pixel order, including duplicates.
        val groupForX = IntArray(width) { x -> cuts.count { x + left >= it } }
        val counts = IntArray(bands.size)
        val starts = IntArray(bands.size) { right }
        val ends = IntArray(bands.size) { left }
        for (point in members) {
            val x = point % stride
            val group = groupForX[x - left]
            counts[group]++
            starts[group] = minOf(starts[group], x)
            ends[group] = maxOf(ends[group], x)
        }
        if (bands.indices.any { counts[it] < 16 || ends[it] - starts[it] + 1 > bands[it].width * 2.2f }) return null
        val out = counts.map { IntArray(it) }
        counts.fill(0)
        for (point in members) {
            val group = groupForX[point % stride - left]
            out[group][counts[group]++] = point
        }
        return Partition(out, cuts)
    }
}
