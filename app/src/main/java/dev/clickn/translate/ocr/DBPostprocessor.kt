// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.ocr

import android.graphics.PointF
import java.util.BitSet


import kotlin.math.hypot

import kotlin.math.sqrt

/**
 * DBNet 后处理纯 Kotlin 实现，对齐 PaddleOCR 官方流水线：
 *   prob_map → bin → BFS 联通域 → 边界点 → 凸包 → 最小外接旋转矩形 → box 得分复核 → unclip 外推。
 *
 * No OpenCV/pyclipper runtime dependency. Optional column separation handles weak probability
 * bridges before unclip; replacing connected components with contours alone does not split them.
 */
object DBPostprocessor {

    /**
     * 旋转矩形 4 个角，按 left-top / right-top / right-bottom / left-bottom 排（针对
     * 接近水平的文字行）。对倾斜矩形，p0->p1 方向就是文字基线方向。
     */
    data class Quad @JvmOverloads constructor(
        val p0: PointF, val p1: PointF, val p2: PointF, val p3: PointF,
        // Unexpanded detector support, distinct from the recognition crop's padding.
        val support: Quad? = null,
    ) {
        val centerX: Float get() = (p0.x + p1.x + p2.x + p3.x) / 4f
        val centerY: Float get() = (p0.y + p1.y + p2.y + p3.y) / 4f
        val width: Float get() = hypot(p1.x - p0.x, p1.y - p0.y)
        val height: Float get() = hypot(p3.x - p0.x, p3.y - p0.y)

        fun axisAlignedBounds(): IntArray {
            val xs = floatArrayOf(p0.x, p1.x, p2.x, p3.x)
            val ys = floatArrayOf(p0.y, p1.y, p2.y, p3.y)
            return intArrayOf(xs.min().toInt(), ys.min().toInt(), xs.max().toInt(), ys.max().toInt())
        }
    }

    private data class IntPoint(val x: Int, val y: Int)

    private data class PixelRun(val y: Int, val left: Int, val right: Int)

    /** Remove a connected component from the row masks by visiting only marked spans. */
    private fun takeComponent(mask: Array<BitSet>, x: Int, y: Int): List<PixelRun> {
        val pending = ArrayList<PixelRun>()
        fun extract(row: Int, seed: Int): Int {
            val bits = mask[row]
            val first = bits.previousClearBit(seed) + 1
            val end = bits.nextClearBit(seed)
            bits.clear(first, end)
            pending.add(PixelRun(row, first, end - 1))
            return end
        }
        extract(y, x)
        var i = 0
        while (i < pending.size) {
            val run = pending[i++]
            fun connect(row: Int) {
                if (row !in mask.indices) return
                var seed = mask[row].nextSetBit(maxOf(run.left - 1, 0))
                while (seed >= 0 && seed <= run.right + 1)
                    seed = mask[row].nextSetBit(extract(row, seed))
            }
            connect(run.y - 1)
            connect(run.y + 1)
        }
        return pending
    }


    private data class Output(val quad: Quad, val split: Boolean)

    @JvmOverloads
    fun extractQuads(
        probMap: Array<FloatArray>, scaleX: Float, scaleY: Float, binThresh: Float,
        scoreThresh: Float, unclipRatio: Float, minSide: Int = 3,
        retainSupport: Boolean = false, columnCutValidator: ((Float, Int, Int) -> Boolean)? = null,
    ): List<Quad> {
        val width = probMap.firstOrNull()?.size ?: return emptyList()
        if (width == 0 || probMap.any { it.size != width } || scaleX <= 0 || scaleY <= 0 ||
            !scaleX.isFinite() || !scaleY.isFinite() || !binThresh.isFinite() ||
            !scoreThresh.isFinite() || !unclipRatio.isFinite()) return emptyList()

        val remaining = Array(probMap.size) { row ->
            BitSet(width).also { bits -> probMap[row].forEachIndexed { x, value ->
                if (value.isFinite() && value >= binThresh) bits.set(x)
            } }
        }
        val paddingLimit = maxOf(4f, minOf(width, probMap.size) * .05f)
        val candidates = ArrayList<Output>()
        fun eligible(box: Quad) = minOf(box.width, box.height) >= minSide && score(probMap, box) >= scoreThresh
        for ((y, row) in remaining.withIndex()) {
            forEachComponent(row, remaining, y) { runs ->
                val count = runs.sumOf { it.right - it.left + 1 }
                if (count < 16) return@forEachComponent
                val endpoints = ArrayList<IntPoint>(runs.size * 2)
                for (run in runs) {
                    endpoints += IntPoint(run.left, run.y)
                    if (run.left != run.right) endpoints += IntPoint(run.right, run.y)
                }
                val parent = fit(endpoints)?.takeIf(::eligible) ?: return@forEachComponent
                val partition = if (columnCutValidator == null ||
                    kotlin.math.abs(parent.p0.y - parent.p1.y) >= parent.width * .1f) null else {
                    val members = IntArray(count)
                    var n = 0
                    for (run in runs) for (x in run.left..run.right) members[n++] = run.y * width + x
                    PaddleTextColumnSplitPolicy.split(probMap, members, binThresh, columnCutValidator)
                }
                val children = partition?.members?.mapNotNull { points ->
                    fit(points.map { IntPoint(it % width, it / width) })?.takeIf(::eligible)
                }.orEmpty()
                val split = children.size > 1 && partition != null && children.size == partition.members.size
                val parentCrop = padded(parent, unclipRatio, paddingLimit)
                val shapes = if (split) children else listOf(parent)
                for ((index, support) in shapes.withIndex()) {
                    val crop = if (split) {
                        val grown = padded(support, unclipRatio, paddingLimit)
                        val minX = minOf(grown.p0.x, grown.p1.x, grown.p2.x, grown.p3.x)
                        val maxX = maxOf(grown.p0.x, grown.p1.x, grown.p2.x, grown.p3.x)
                        val cuts = requireNotNull(partition).cuts
                        val lo = cuts.getOrNull(index - 1) ?: Float.NEGATIVE_INFINITY
                        val hi = cuts.getOrNull(index) ?: Float.POSITIVE_INFINITY
                        val left = minX.coerceIn(lo, hi)
                        val right = maxX.coerceIn(lo, hi)
                        Quad(PointF(left, parentCrop.p0.y), PointF(right, parentCrop.p1.y),
                            PointF(right, parentCrop.p2.y), PointF(left, parentCrop.p3.y))
                    } else parentCrop
                    val core = if (retainSupport || columnCutValidator != null) support.scale(scaleX, scaleY) else null
                    candidates += Output(crop.scale(scaleX, scaleY).copy(support = core), split)
                }
            }
        }
        return protectNeighborColumns(candidates)
    }

    private inline fun forEachComponent(row: BitSet, mask: Array<BitSet>, y: Int, handle: (List<PixelRun>) -> Unit) {
        var column = row.nextSetBit(0)
        while (column >= 0) {
            handle(takeComponent(mask, column, y))
            column = row.nextSetBit(column)
        }
    }

    private inline fun Quad.mapPoints(convert: (PointF) -> PointF) =
        Quad(convert(p0), convert(p1), convert(p2), convert(p3))

    private fun Quad.scale(x: Float, y: Float) = mapPoints { PointF(it.x * x, it.y * y) }

    private fun protectNeighborColumns(candidates: List<Output>): List<Quad> {
        if (candidates.none { it.split }) return candidates.map { it.quad }
        val cores = candidates.mapNotNull { it.quad.support }
        val leftNeighbors = cores.sortedByDescending { it.p1.x }
        val rightNeighbors = cores.sortedBy { it.p0.x }
        return candidates.map { (crop, split) ->
            if (!split) return@map crop
            val core = checkNotNull(crop.support)
            fun touchesVertically(other: Quad) = minOf(core.p3.y, other.p3.y) - maxOf(core.p0.y, other.p0.y) >=
                .4f * minOf(core.height, other.height)
            val left = leftNeighbors.firstOrNull { it.p1.x < core.p0.x && touchesVertically(it) }
            val right = rightNeighbors.firstOrNull { it.p0.x > core.p1.x && touchesVertically(it) }
            val minX = left?.let { (it.p1.x + core.p0.x) * .5f } ?: Float.NEGATIVE_INFINITY
            val maxX = right?.let { (it.p0.x + core.p1.x) * .5f } ?: Float.POSITIVE_INFINITY
            crop.mapPoints { PointF(it.x.coerceIn(minX, maxX), it.y) }.copy(support = core)
        }
    }

    /** For each occupied X only the top and bottom samples can lie on the hull. */
    private fun outline(points: List<IntPoint>): List<IntPoint> {
        if (points.size < 3) return emptyList()
        val first = points.minOf { it.x }
        val last = points.maxOf { it.x }
        if (first == last) return emptyList()
        val top = IntArray(last - first + 1) { Int.MAX_VALUE }
        val bottom = IntArray(top.size) { Int.MIN_VALUE }
        for ((x, y) in points) {
            val index = x - first
            if (y < top[index]) top[index] = y
            if (y > bottom[index]) bottom[index] = y
        }
        fun chain(samples: IntArray, indices: IntProgression, missing: Int): MutableList<IntPoint> {
            val result = ArrayList<IntPoint>()
            for (i in indices) {
                if (samples[i] == missing) continue
                val point = IntPoint(i + first, samples[i])
                while (result.size >= 2) {
                    val a = result[result.lastIndex - 1]
                    val b = result.last()
                    val turn = (b.x - a.x).toLong() * (point.y - b.y) -
                        (b.y - a.y).toLong() * (point.x - b.x)
                    if (turn > 0) break
                    result.removeAt(result.lastIndex)
                }
                result += point
            }
            return result
        }
        val upper = chain(top, top.indices, Int.MAX_VALUE)
        val lower = chain(bottom, bottom.indices.reversed(), Int.MIN_VALUE)
        if (upper.last() == lower.first()) lower.removeAt(0)
        if (lower.isNotEmpty() && lower.last() == upper.first()) lower.removeAt(lower.lastIndex)
        upper.addAll(lower)
        return upper
    }

    /** Each supporting vertex advances around the convex polygon at most once per complete rotation. */
    private fun fit(points: List<IntPoint>): Quad? {
        val hull = outline(points)
        if (hull.size < 3) return null
        val supports = IntArray(4) { -1 }
        fun extent(slot: Int, axisX: Double, axisY: Double): Double {
            fun projection(i: Int) = hull[i].x * axisX + hull[i].y * axisY
            var i = supports[slot]
            if (i < 0) {
                i = hull.indices.maxBy { projection(it) }
            } else {
                var n = 0
                while (++n < hull.size) {
                    val next = (i + 1) % hull.size
                    if (projection(next) < projection(i)) break
                    i = next
                }
            }
            supports[slot] = i
            return projection(i)
        }
        var area = Double.POSITIVE_INFINITY
        var winner: Quad? = null
        for ((i, a) in hull.withIndex()) {
            val b = hull[(i + 1) % hull.size]
            val dx = (b.x - a.x).toDouble()
            val dy = (b.y - a.y).toDouble()
            val length = sqrt(dx * dx + dy * dy)
            val ux = dx / length
            val uy = dy / length
            val u0 = -extent(0, -ux, -uy)
            val u1 = extent(1, ux, uy)
            val v0 = -extent(2, uy, -ux)
            val v1 = extent(3, -uy, ux)
            val footprint = (u1 - u0) * (v1 - v0)
            if (u1 - u0 <= 1 || v1 - v0 <= 1 || footprint >= area) continue
            area = footprint
            fun xy(u: Double, v: Double) = PointF((ux * u - uy * v).toFloat(), (uy * u + ux * v).toFloat())
            val corners = arrayOf(xy(u0,v0), xy(u1,v0), xy(u1,v1), xy(u0,v1))
            corners.sortBy { it.x }
            val (l0, l1, r0, r1) = corners
            val leftTop = if (l0.y <= l1.y) l0 else l1
            val rightTop = if (r0.y <= r1.y) r0 else r1
            winner = Quad(leftTop, rightTop, if (rightTop === r0) r1 else r0, if (leftTop === l0) l1 else l0)
        }
        return winner
    }

    /** One left and one right crossing per scanline of a convex rectangle (pixel-centre convention). */
    private fun score(image: Array<FloatArray>, box: Quad): Float {
        val corners = arrayOf(box.p0, box.p1, box.p2, box.p3)
        val firstRow = maxOf(0, kotlin.math.ceil(corners.minOf { it.y }.toDouble() - .5).toInt())
        val endRow = minOf(image.size, kotlin.math.ceil(corners.maxOf { it.y }.toDouble() - .5).toInt())
        if (firstRow >= endRow) return 0f
        val left = FloatArray(endRow - firstRow) { Float.POSITIVE_INFINITY }
        val right = FloatArray(left.size) { Float.NEGATIVE_INFINITY }
        for (i in corners.indices) {
            val a = corners[i]
            val b = corners[(i + corners.lastIndex) % corners.size]
            val from = maxOf(firstRow, kotlin.math.ceil(minOf(a.y, b.y).toDouble() - .5).toInt())
            val to = minOf(endRow, kotlin.math.ceil(maxOf(a.y, b.y).toDouble() - .5).toInt())
            for (row in from until to) {
                val x = (b.x - a.x) * (row + .5f - a.y) / (b.y - a.y) + a.x
                val k = row - firstRow
                if (x < left[k]) left[k] = x
                if (x > right[k]) right[k] = x
            }
        }
        var total = 0.0
        var count = 0
        for (k in left.indices) {
            val row = image[firstRow + k]
            val from = maxOf(0, kotlin.math.ceil(left[k].toDouble() - .5).toInt())
            val end = minOf(row.size, kotlin.math.ceil(right[k].toDouble() - .5).toInt())
            if (end <= from) continue
            count += end - from
            for (x in from until end) {
                val pixel = row[x]
                if (pixel.isFinite()) total += pixel
            }
        }
        return if (count == 0) 0f else (total / count).toFloat()
    }

    private fun padded(box: Quad, ratio: Float, limit: Float): Quad {
        val u = box.width
        val v = box.height
        if (minOf(u, v) <= 1f) return box
        val pad = minOf(limit, u * v * ratio / (2f * (u + v)))
        val ax = (box.p1.x - box.p0.x) / u
        val ay = (box.p1.y - box.p0.y) / u
        val bx = (box.p3.x - box.p0.x) / v
        val by = (box.p3.y - box.p0.y) / v
        fun corner(p: PointF, along: Float, across: Float) =
            PointF(p.x + along * ax + across * bx, p.y + along * ay + across * by)
        return Quad(corner(box.p0, -pad, -pad), corner(box.p1, pad, -pad),
            corner(box.p2, pad, pad), corner(box.p3, -pad, pad))
    }
}
