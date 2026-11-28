package dev.clickn.translate.ocr

import kotlin.math.ceil
import kotlin.math.sqrt

internal object TextRepairSolidCoverage {
    data class Plan(
        val repairMask: BooleanArray,
        val existingExpansionPx: Int,
        val solidExpansionPx: Int,
    ) {
        val repairPixelCount: Int = repairMask.count { it }
    }

    fun plan(
        width: Int,
        height: Int,
        baseMask: BooleanArray,
        coreMask: BooleanArray,
        coordinateScale: Float,
    ): Plan {
        require(width > 0 && height > 0 && width.toLong() * height == baseMask.size.toLong())
        require(coreMask.size == baseMask.size && coordinateScale > 0f)
        var coreCount = 0
        var baseCount = 0
        for (i in coreMask.indices) {
            if (baseMask[i]) baseCount++
            if (coreMask[i]) {
                require(baseMask[i])
                coreCount++
            }
        }
        require(coreCount > 0)
        val existing = if (coreCount == baseCount) 0 else depthFromCore(width, height, baseMask, coreMask, baseCount)
        val steps = ceil(sqrt((existing / coordinateScale).toDouble())).toInt().coerceAtLeast(1)
        val radius = ceil(steps * coordinateScale).toInt().coerceAtLeast(1)
        val mask = if (baseCount == baseMask.size) baseMask.copyOf() else expandRuns(baseMask, width, height, radius)
        return Plan(mask, existing, radius)
    }

    private fun depthFromCore(
        width: Int, height: Int, base: BooleanArray, core: BooleanArray, baseCount: Int,
    ): Int {
        val visited = core.copyOf()
        val queue = IntArray(baseCount)
        var tail = 0
        for (i in core.indices) if (core[i]) queue[tail++] = i
        var head = 0
        var depth = 0
        while (head < tail) {
            val end = tail
            while (head < end) {
                val pixel = queue[head++]
                val y = pixel / width
                val x = pixel % width
                val left = maxOf(0, x - 1)
                val right = minOf(width - 1, x + 1)
                for (ny in maxOf(0, y - 1)..minOf(height - 1, y + 1)) {
                    val row = ny * width
                    for (next in row + left..row + right) {
                        if (base[next] && !visited[next]) {
                            visited[next] = true
                            queue[tail++] = next
                        }
                    }
                }
            }
            if (tail > end) depth++
        }
        return depth
    }

    private fun expandRuns(base: BooleanArray, width: Int, height: Int, radius: Int): BooleanArray {
        val squared = radius.toLong() * radius
        val w = width - 1L
        val h = height - 1L
        if (squared >= w * w + h * h) return BooleanArray(base.size) { true }
        val reach = IntArray(minOf(height - 1, radius) + 1) { dy ->
            sqrt((squared - dy.toLong() * dy).toDouble()).toInt().coerceAtMost(width - 1)
        }
        val result = BooleanArray(base.size)
        // The union of adjacent disks on one source row is a single span on each output row.
        for (y in 0 until height) {
            val sourceRow = y * width
            var x = 0
            while (x < width) {
                if (!base[sourceRow + x]) {
                    x++
                    continue
                }
                val start = x
                do { x++ } while (x < width && base[sourceRow + x])
                for (dy in -minOf(y, reach.lastIndex)..minOf(height - 1 - y, reach.lastIndex)) {
                    val margin = reach[kotlin.math.abs(dy)]
                    val row = (y + dy) * width
                    val left = (start - margin).coerceAtLeast(0)
                    val right = x + minOf(margin, width - x)
                    result.fill(true, row + left, row + right)
                }
            }
        }
        return result
    }
}
