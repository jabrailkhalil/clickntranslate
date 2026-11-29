package dev.clickn.translate.capture

import kotlin.math.abs
import kotlin.math.sqrt

internal data class SettledPageFrame(val width: Int, val height: Int, val contextId: Int,
                                     val luminance: ByteArray, val visible: BooleanArray)

internal object SettledPageVisualPolicy {
    private const val tileSize = 8

    fun visibility(width: Int, height: Int, sampleSize: Int, exclusions: List<OverlayCaptureRect>): BooleanArray {
        require(width > 0 && height > 0 && sampleSize > 0 && sampleSize.toLong() * sampleSize <= Int.MAX_VALUE)
        val visible = BooleanArray(sampleSize * sampleSize) { true }
        // Map both edges outwards, including the one-cell border used by filtered screen captures.
        fun low(value: Int, size: Int) = ((maxOf(0, value).toLong() * sampleSize / size) - 1).coerceAtLeast(0).toInt()
        fun high(value: Int, size: Int) =
            ((minOf(size, value).toLong() * sampleSize + size - 1) / size + 1).coerceAtMost(sampleSize.toLong()).toInt()
        for (e in exclusions) {
            if (e.isEmpty || e.right <= 0 || e.bottom <= 0 || e.left >= width || e.top >= height) continue
            val start = low(e.left, width)
            val end = high(e.right, width)
            for (y in low(e.top, height) until high(e.bottom, height)) {
                visible.fill(false, y * sampleSize + start, y * sampleSize + end)
            }
        }
        return visible
    }

    fun comparable(a: SettledPageFrame, b: SettledPageFrame) =
        a.contextId == b.contextId && a.width == b.width && a.height == b.height && a.luminance.size == b.luminance.size

    fun similarity(a: SettledPageFrame, b: SettledPageFrame): Float? {
        val length = a.luminance.size
        if (length == 0 || !comparable(a,b) || length != a.visible.size || length != b.visible.size) return null
        val side = sqrt(length.toDouble()).toInt()
        val columns = if (side * side == length) (side + tileSize - 1) / tileSize else 0
        val losses = DoubleArray(columns * columns) { -1.0 }
        var total = 0L
        var count = 0
        fun difference(i: Int) = abs((a.luminance[i].toInt() and 255) - (b.luminance[i].toInt() and 255))
        if (columns == 0) {
            for (i in 0 until length) if (a.visible[i] && b.visible[i]) {
                count++
                total += difference(i)
            }
        } else for (tile in losses.indices) {
            val x0 = (tile % columns) * tileSize
            val y0 = (tile / columns) * tileSize
            val x1 = minOf(x0 + tileSize, side)
            val y1 = minOf(y0 + tileSize, side)
            var visible = 0
            var sum = 0
            for (y in y0 until y1) for (i in (y * side + x0) until (y * side + x1)) {
                if (a.visible[i] && b.visible[i]) { visible++; sum += difference(i) }
            }
            if (4 * visible >= 3 * (x1 - x0) * (y1 - y0)) losses[tile] = sum / (255.0 * visible)
            count += visible
            total += sum
        }
        if (count * 10L < length) return null
        var loss = total / (255.0 * count)
        // A clock or caret can change a single tile. A sustained local change needs two adjacent witnesses.
        for (i in losses.indices) {
            val own = losses[i]
            if (own <= loss) continue
            val x = i % columns
            val y = i / columns
            val left = if (x > 0) losses[i - 1] else -1.0
            val right = if (x + 1 < columns) losses[i + 1] else -1.0
            val up = if (y > 0) losses[i - columns] else -1.0
            val down = if (y + 1 < columns) losses[i + columns] else -1.0
            val second = maxOf(minOf(left, right), minOf(up, down), minOf(maxOf(left, right), maxOf(up, down)))
            loss = maxOf(loss, minOf(own, second))
        }
        return (1.0 - loss).toFloat().coerceIn(0f, 1f)
    }
}
