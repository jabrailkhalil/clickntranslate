package dev.clickn.translate.ocr

import java.util.BitSet
import kotlin.math.abs

internal object AdaptiveTextEraseCompletionPolicy {
    enum class Strategy { OBSERVED_SUPPORT, ADAPTIVE_GROWTH, SEMANTIC_REGION, REJECTED }

    data class Result(
        val mask: BooleanArray,
        val strategy: Strategy,
        val reliable: Boolean,
        val semanticPixels: Int,
        val coveredSemanticPixels: Int,
        val boundarySamples: Int,
        val boundaryInlierFraction: Float,
        val boundaryColorSpread: Float,
    ) {
        val semanticCoverage: Float
            get() = if (semanticPixels == 0) 1f else coveredSemanticPixels.toFloat() / semanticPixels
    }

    fun refine(
        width: Int,
        height: Int,
        sourceArgb: IntArray,
        seedMask: BooleanArray,
        supportMask: BooleanArray,
        semanticMask: BooleanArray,
    ): Result {
        require(width > 0 && height > 0 && width.toLong() * height == sourceArgb.size.toLong())
        require(seedMask.size == sourceArgb.size && supportMask.size == sourceArgb.size && semanticMask.size == sourceArgb.size)
        val observed = BooleanArray(sourceArgb.size)
        var semantic = 0
        var covered = 0
        var left = width
        var top = height
        var right = 0
        var bottom = 0
        var supportPixels = 0
        var supportLeft = width
        var supportRight = 0
        var supportTop = height
        var supportBottom = 0
        for (y in 0 until height) for (x in 0 until width) {
            val i = y * width + x
            observed[i] = seedMask[i] || supportMask[i]
            if (semanticMask[i]) {
                semantic++
                if (observed[i]) covered++
                left = minOf(left, x)
                right = maxOf(right, x + 1)
                top = minOf(top, y)
                bottom = maxOf(bottom, y + 1)
            }
            if (supportMask[i]) {
                supportPixels++
                supportLeft = minOf(supportLeft, x)
                supportRight = maxOf(supportRight, x + 1)
                supportTop = minOf(supportTop, y)
                supportBottom = maxOf(supportBottom, y + 1)
            }
        }
        if (semantic == 0 || covered.toFloat() / semantic >= 0.98f) {
            return Result(observed, Strategy.OBSERVED_SUPPORT, true, semantic, covered, 0, 1f, 0f)
        }
        fun reject() = Result(observed, Strategy.REJECTED, false, semantic, covered, 0, 0f, Float.POSITIVE_INFINITY)
        var inner = 0
        var candidateSize = 0
        var outsideSemanticBounds = false
        val candidate = BooleanArray(observed.size) { i ->
            val include = observed[i] || semanticMask[i]
            if (include) {
                candidateSize++
                if (!seedMask[i]) inner++
                if (!semanticMask[i] && !outsideSemanticBounds) {
                    val x = i % width
                    val y = i / width
                    outsideSemanticBounds = x < left || x >= right || y < top || y >= bottom
                }
            }
            include
        }
        if (inner < 12) return reject()

        val innerHistogram = IntArray(3 * 256)
        val innerStride = stride(inner)
        var innerIndex = 0
        var innerSamples = 0
        for (i in candidate.indices) {
            if (!candidate[i] || seedMask[i]) continue
            if (innerIndex++ % innerStride == 0) {
                record(innerHistogram, sourceArgb[i])
                innerSamples++
            }
        }
        val red = rank(innerHistogram, 0, innerSamples / 2)
        val green = rank(innerHistogram, 256, innerSamples / 2)
        val blue = rank(innerHistogram, 512, innerSamples / 2)
        val semanticWidth = right - left
        val semanticHeight = bottom - top
        val thickness = (minOf(semanticWidth, semanticHeight) / 80).coerceIn(1, 4)
        val shell = BitSet(candidate.size)
        if (!outsideSemanticBounds && candidateSize == semanticWidth * semanticHeight) {
            val outerLeft = maxOf(0, left - thickness)
            val outerRight = right + minOf(width - right, thickness)
            for (y in maxOf(0, top - thickness) until (bottom + minOf(height - bottom, thickness))) {
                val row = y * width
                if (y < top || y >= bottom) {
                    shell.set(row + outerLeft, row + outerRight)
                } else {
                    shell.set(row + outerLeft, row + left)
                    shell.set(row + right, row + outerRight)
                }
            }
        } else {
            visitNeighborhood(width, height, thickness, candidate) { i, present ->
                if (present && !candidate[i]) shell.set(i)
            }
        }
        val shellSize = shell.cardinality()
        if (shellSize < 12) return reject()
        val outerStride = stride(shellSize)
        var outer = 0
        var inliers = 0
        var shellIndex = 0
        val deviations = IntArray(256)
        var i = shell.nextSetBit(0)
        while (i >= 0) {
            if (shellIndex++ % outerStride == 0) {
                val color = sourceArgb[i]
                val d = maxOf(abs(red - (color ushr 16 and 255)),
                    abs(green - (color ushr 8 and 255)), abs(blue - (color and 255)))
                deviations[d]++
                if (d <= 28) inliers++
                outer++
            }
            i = shell.nextSetBit(i + 1)
        }
        val fraction = inliers.toFloat() / outer
        val spread = rank(deviations, 0, ((outer - 1) * .9f).toInt())
        if (fraction < .82f || spread > 42) return reject()
        val radius = ((maxOf(semanticWidth, semanticHeight).toLong() * 3 + 3) / 4).toInt()
        val fullSupportRectangle = supportPixels > 0 &&
            supportPixels == (supportRight - supportLeft) * (supportBottom - supportTop)
        val insideGrowth = fullSupportRectangle && supportLeft - left <= radius && right - supportRight <= radius &&
            supportTop - top <= radius && bottom - supportBottom <= radius
        val adaptive = insideGrowth || (supportPixels > 0 && canReachAll(width, height, radius, supportMask, semanticMask, observed))
        return Result(candidate, if (adaptive) Strategy.ADAPTIVE_GROWTH else Strategy.SEMANTIC_REGION,
            true, semantic, semantic, outer, fraction, spread.toFloat())
    }

    private fun canReachAll(
        width: Int,
        height: Int,
        radius: Int,
        support: BooleanArray,
        semantic: BooleanArray,
        observed: BooleanArray,
    ): Boolean {
        visitNeighborhood(width, height, radius, support) { i, close ->
            if (semantic[i] && !observed[i] && !close) return false
        }
        return true
    }

    // Slide a square window with one column sum per x coordinate.
    private inline fun visitNeighborhood(
        width: Int,
        height: Int,
        radius: Int,
        mask: BooleanArray,
        visit: (index: Int, present: Boolean) -> Unit,
    ) {
        val columns = IntArray(width)
        for (y in 0..minOf(radius, height - 1)) {
            val row = y * width
            for (x in 0 until width) if (mask[row + x]) columns[x]++
        }
        for (y in 0 until height) {
            var hits = 0
            for (x in 0..minOf(width - 1, radius)) hits += columns[x]
            val row = y * width
            for (x in 0 until width) {
                visit(row + x, hits > 0)
                if (x >= radius) hits -= columns[x - radius]
                if (x < width - radius - 1) hits += columns[x + radius + 1]
            }
            if (y >= radius) {
                val leaving = (y - radius) * width
                for (x in 0 until width) if (mask[leaving + x]) columns[x]--
            }
            if (y < height - radius - 1) {
                val entering = (y + radius + 1) * width
                for (x in 0 until width) if (mask[entering + x]) columns[x]++
            }
        }
    }

    private fun stride(count: Int): Int = 1 + (count - 1) / 4096

    private fun record(histogram: IntArray, color: Int) {
        histogram[color ushr 16 and 255]++
        histogram[256 + (color ushr 8 and 255)]++
        histogram[512 + (color and 255)]++
    }

    private fun rank(histogram: IntArray, offset: Int, index: Int): Int {
        var remaining = index
        for (value in 0 until 255) {
            remaining -= histogram[offset + value]
            if (remaining < 0) return value
        }
        return 255
    }
}
