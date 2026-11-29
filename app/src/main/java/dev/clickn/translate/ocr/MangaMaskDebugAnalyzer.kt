package dev.clickn.translate.ocr

import dev.clickn.translate.ocr.BubbleClusterer.IntRect
import kotlin.math.abs
import kotlin.math.ceil
import kotlin.math.floor
import kotlin.math.roundToInt

internal object MangaMaskDebugAnalyzer {
    data class Point(val x: Float, val y: Float)

    data class Polygon(val points: List<Point>) {
        init { require(points.size >= 3) }
        val bounds: IntRect
            get() = IntRect(floor(points.minOf { it.x }).toInt(), floor(points.minOf { it.y }).toInt(),
                ceil(points.maxOf { it.x }).toInt(), ceil(points.maxOf { it.y }).toInt())
    }

    data class BubbleInput(val contentBounds: IntRect, val memberIndices: List<Int>,
        val searchBounds: IntRect? = null, val retrySearchBounds: IntRect? = null,
        val useExactSearchBounds: Boolean = false)

    data class BubbleDiagnostic(val roi: IntRect, val accepted: Boolean, val confidence: Float,
        val reason: String, val regionPixels: Int, val attempts: Int = 1, val memberCoverage: Float = 0f)

    data class Analysis(val textEraseMask: BooleanArray, val bubbleInteriorMask: BooleanArray,
        val bubbles: List<BubbleDiagnostic>) {
        val acceptedBubbleCount get() = bubbles.count(BubbleDiagnostic::accepted)
    }

    internal data class EdgeTestResult(val mask: BooleanArray?, val regionPixels: Int, val reason: String)

    internal class BubbleTiming {
        var backgroundNs = 0L
        var luminanceNs = 0L
        var candidateBuildNs = 0L
        var seedNs = 0L
        var floodNs = 0L
        var edgeNs = 0L
        var fillNs = 0L
        var coverageAndCopyNs = 0L
    }
    internal class Workspace { internal val background = BubbleBackgroundStatistics.Scratch() }

    private fun IntRect.clip(width: Int, height: Int) = IntRect(left.coerceIn(0, width), top.coerceIn(0, height),
        right.coerceIn(0, width), bottom.coerceIn(0, height))
    private fun IntRect.grow(amount: Int) = IntRect(left - amount, top - amount, right + amount, bottom + amount)

    // Half-open row intersections preserve the pixel-center convention of the detector.
    internal fun pointInPolygon(x: Float, y: Float, points: List<Point>): Boolean {
        var odd = false
        var previous = points.last()
        for (p in points) {
            if ((y < previous.y) != (y < p.y)) {
                val intercept = p.x + (previous.x - p.x) * (y - p.y) / (previous.y - p.y + 1e-6f)
                if (x < intercept) odd = !odd
            }
            previous = p
        }
        return odd
    }

    private class Footprint(val shape: Polygon, width: Int, height: Int) {
        val box = shape.bounds.clip(width, height)
        val inside = BooleanArray(box.width * box.height)
        init {
            var i = 0
            for (y in box.top until box.bottom) for (x in box.left until box.right) {
                inside[i++] = pointInPolygon(x + .5f, y + .5f, shape.points)
            }
        }
        fun covers(x: Int, y: Int) = x in box.left until box.right && y in box.top until box.bottom &&
            inside[(y - box.top) * box.width + x - box.left]

        inline fun visit(area: IntRect = box, stride: Int = 1, block: (Int,Int,Int) -> Unit) {
            val left = maxOf(box.left, area.left)
            val top = maxOf(box.top, area.top)
            for (y in top until minOf(box.bottom, area.bottom) step stride) {
                val offset = (y - box.top) * box.width - box.left
                for (x in left until minOf(box.right, area.right) step stride) {
                    if (inside[offset + x]) block(x, y, offset + x)
                }
            }
        }

        fun seedOrder(stride: Int): MangaSeedSearchOrder {
            val cx = shape.points.map { it.x }.average().toFloat()
            val cy = shape.points.map { it.y }.average().toFloat()
            val ids = IntArray(inside.size)
            val distances = FloatArray(inside.size)
            var used = 0
            visit { x, y, _ ->
                val dx = x + .5f - cx
                val dy = y + .5f - cy
                ids[used] = y * stride + x
                distances[used++] = dx * dx + dy * dy
            }
            return MangaSeedSearchOrder.prepare(stride, ids, distances, used)
        }
    }

    internal fun rasterizePolygons(width: Int, height: Int, polygons: List<Polygon>): BooleanArray {
        val union = BooleanArray(width * height)
        for (polygon in polygons) Footprint(polygon, width, height).visit { x, y, _ -> union[y * width + x] = true }
        return union
    }

    private fun gray(argb: Int) =
        (299 * (argb ushr 16 and 255) + 587 * (argb ushr 8 and 255) + 114 * (argb and 255)) / 1000

    private fun rank(bins: IntArray, rank: Int): Int {
        var left = rank
        for (i in bins.indices) {
            left -= bins[i]
            if (left < 0) return i
        }
        throw IllegalArgumentException("Luminance rank outside sample")
    }

    // Otsu separation with polarity determined by the background around the OCR polygon.
    private fun inkRange(bins: IntArray, neighbors: IntArray): IntRange? {
        val count = bins.sum()
        if (count < 16 || rank(bins, ((count - 1) * .9f).roundToInt()) -
            rank(bins, ((count - 1) * .1f).roundToInt()) < 24) return null
        val sum = bins.indices.sumOf { it.toLong() * bins[it] }
        var darkCount = 0
        var darkSum = 0L
        var split = 0
        var peak = -1.0
        var darkPopulation = 0
        var meanDark = 0.0
        var meanBright = 0.0
        for (level in 0 until 255) {
            darkSum += level.toLong() * bins[level]
            darkCount += bins[level]
            val brightCount = count - darkCount
            if (brightCount == 0) break
            if (darkCount == 0) continue
            val low = darkSum.toDouble() / darkCount
            val high = (sum - darkSum).toDouble() / brightCount
            val distance = low - high
            val score = darkCount.toDouble() * brightCount * distance * distance
            if (score > peak) {
                peak = score
                split = level
                darkPopulation = darkCount
                meanDark = low
                meanBright = high
            }
        }
        var inkIsDark = darkPopulation <= count - darkPopulation
        if (neighbors.size >= 16) {
            val surrounding = IntArray(256)
            for (color in neighbors) surrounding[gray(color)]++
            val median = rank(surrounding, neighbors.size / 2)
            val delta = abs(meanDark - median) - abs(meanBright - median)
            if (delta != 0.0) inkIsDark = delta > 0
        }
        return if (inkIsDark) 0..split else (split + 1)..255
    }

    private fun eraseText(width: Int, height: Int, argb: IntArray, probability: BooleanArray,
        shapes: List<Footprint>): BooleanArray {
        val core = BooleanArray(argb.size)
        val union = BooleanArray(argb.size)
        for (shape in shapes) {
            val bounds = shape.box
            if (shape.inside.isEmpty()) continue
            val bins = IntArray(256)
            shape.visit { x, y, _ ->
                val at = y * width + x
                union[at] = true
                if (probability[at]) bins[gray(argb[at])]++
            }
            val margin = (.25f * minOf(bounds.width, bounds.height)).roundToInt().coerceIn(2, 24)
            val outer = bounds.grow(margin).clip(width, height)
            val ring = IntArray(outer.width * outer.height)
            var used = 0
            for (y in outer.top until outer.bottom) for (x in outer.left until outer.right) {
                if (!probability[y * width + x] && !shape.covers(x, y)) ring[used++] = argb[y * width + x]
            }
            val neighbors = ring.copyOf(used)
            val range = inkRange(bins, neighbors)
            val strong = BooleanArray(shape.inside.size)
            shape.visit { x, y, local ->
                val at = y * width + x
                strong[local] = probability[at] && (range == null || gray(argb[at]) in range)
            }
            val confirmed = if (range == null) strong else {
                val colors = IntArray(strong.size)
                for (row in 0 until bounds.height) {
                    val from = (bounds.top + row) * width + bounds.left
                    argb.copyInto(colors, row * bounds.width, from, from + bounds.width)
                }
                TextForegroundMaskCompleter.complete(bounds.width, bounds.height, colors, strong, shape.inside,
                    backgroundSamples = neighbors).mask
            }
            for (i in confirmed.indices) if (confirmed[i]) core[(bounds.top + i / bounds.width) * width + bounds.left + i % bounds.width] = true
        }
        if (shapes.isEmpty()) return core
        val wide = BinarySquareDilation.dilate(core, width, height, 1)
        for (i in wide.indices) wide[i] = wide[i] && union[i]
        return wide
    }

    private class Region(val roi: IntRect, imageWidth: Int, argb: IntArray,
        background: BubbleBackgroundStatistics.Estimate) {
        val w = roi.width
        val h = roi.height
        val light = IntArray(w * h)
        val distance = IntArray(light.size)
        private val queue = IntArray(light.size)

        init {
            var pos = 0
            for (y in roi.top until roi.bottom) for (x in roi.left until roi.right) {
                val rgb = argb[y * imageWidth + x]
                val r = (rgb ushr 16 and 255) - background.red
                val g = (rgb ushr 8 and 255) - background.green
                val b = (rgb and 255) - background.blue
                light[pos] = gray(rgb)
                distance[pos++] = r * r + g * g + b * b
            }
        }

        private inner class Fill(private val surface: BooleanArray, private val desired: Boolean) {
            val reached = BooleanArray(surface.size)
            var count = 0
            var open = false
            fun seed(at: Int) {
                if (surface[at] == desired && !reached[at]) {
                    reached[at] = true
                    queue[count++] = at
                }
            }
            fun travel() {
                var next = 0
                while (next < count) {
                    val at = queue[next++]
                    val x = at % w
                    val y = at / w
                    if (x == 0 || y == 0 || x == w - 1 || y == h - 1) open = true
                    if (x > 0) seed(at - 1)
                    if (x < w - 1) seed(at + 1)
                    if (y > 0) seed(at - w)
                    if (y < h - 1) seed(at + w)
                }
            }
        }

        fun component(mask: BooleanArray, seeds: List<Int>, minPixels: Int, edge: Boolean): EdgeTestResult {
            val prefix = if (edge) "edge_" else ""
            val fill = Fill(mask, true)
            if (seeds.isEmpty()) return EdgeTestResult(null, 0, if (edge) "edge_no_seed" else "no_background_seed")
            for (seed in seeds) fill.seed(seed)
            fill.travel()
            val reason = when {
                fill.count < minPixels -> prefix + "region_too_small"
                fill.open -> if (edge) "edge_region_leaked" else "region_leaked_to_roi"
                fill.count >= (.82f * mask.size).roundToInt() -> prefix + "region_too_large"
                else -> return EdgeTestResult(fill.reached, fill.count, if (edge) "accepted_edge" else "accepted")
            }
            return EdgeTestResult(null, fill.count, reason)
        }

        fun edges(low: Int, seeds: List<MangaSeedSearchOrder>): EdgeTestResult {
            val cutoff = (low - 32).coerceIn(24, 64)
            val boundary = BooleanArray(light.size)
            for (y in 0 until h) for (x in 0 until w) {
                val at = y * w + x
                val dx = light[y * w + minOf(x + 1, w - 1)] - light[y * w + maxOf(x - 1, 0)]
                val dy = light[minOf(y + 1, h - 1) * w + x] - light[maxOf(y - 1, 0) * w + x]
                boundary[at] = light[at] <= cutoff || abs(dx) + abs(dy) >= 72
            }
            val passable = BinarySquareDilation.dilate(boundary, w, h, 1)
            for (i in passable.indices) passable[i] = !passable[i]
            return component(passable, seeds.mapNotNull { it.nearest(passable, roi) }, 24, true)
        }

        fun solid(shape: BooleanArray): BooleanArray {
            val exterior = Fill(shape, false)
            for (x in 0 until w) { exterior.seed(x); exterior.seed((h - 1) * w + x) }
            for (y in 0 until h) { exterior.seed(y * w); exterior.seed((y + 1) * w - 1) }
            exterior.travel()
            for (i in shape.indices) shape[i] = !exterior.reached[i]
            return shape
        }
    }

    private fun regions(input: BubbleInput, content: IntRect, width: Int, height: Int): List<IntRect> {
        val box = input.searchBounds ?: content
        if (input.searchBounds != null && input.useExactSearchBounds) {
            return listOfNotNull(box, input.retrySearchBounds).map { it.clip(width, height) }.distinct()
        }
        val pad = (.35f * maxOf(box.width, box.height)).roundToInt().coerceIn(32, 160)
        return listOf(box.grow(pad).clip(width, height), box.grow(2 * pad).clip(width, height)).distinct()
    }

    private fun background(width: Int, argb: IntArray, roi: IntRect, members: List<Footprint>,
        scratch: BubbleBackgroundStatistics.Scratch): BubbleBackgroundStatistics.Estimate? {
        val capacity = members.sumOf { m ->
            val w = (minOf(m.box.right, roi.right) - maxOf(m.box.left, roi.left)).coerceAtLeast(0)
            val h = (minOf(m.box.bottom, roi.bottom) - maxOf(m.box.top, roi.top)).coerceAtLeast(0)
            ((w + 2) / 3) * ((h + 2) / 3)
        }
        scratch.ensureSampleCapacity(capacity)
        var used = 0
        for (m in members) m.visit(roi, 3) { x, y, _ -> scratch.samples[used++] = argb[y * width + x] }
        return if (used >= 12) scratch.estimate(used, .45f, .30f) else null
    }

    private inline fun <T> timed(timing: BubbleTiming?, store: (BubbleTiming, Long) -> Unit, action: () -> T): T {
        if (timing == null) return action()
        val before = System.nanoTime()
        return action().also { store(timing, System.nanoTime() - before) }
    }

    private val retryReasons = setOf("edge_region_leaked", "edge_region_too_large", "region_leaked_to_roi", "region_too_large")

    private fun estimate(width: Int, height: Int, argb: IntArray, bubble: BubbleInput, members: List<Footprint>,
        output: BooleanArray, workspace: Workspace, timing: BubbleTiming?): BubbleDiagnostic {
        val content = bubble.contentBounds.clip(width, height)
        fun rejected(box: IntRect, cause: String, n: Int = 1, size: Int = 0, coverage: Float = 0f) =
            BubbleDiagnostic(box, false, 0f, cause, size, n, coverage)
        if (members.isEmpty()) return rejected(content, "no_members")
        if (minOf(content.width, content.height) <= 0) return rejected(content, "empty_content")
        if (maxOf(content.width, content.height) < maxOf(24, minOf(width, height) / 40) ||
            content.width.toLong() * content.height < maxOf(256L, width.toLong() * height / 4000)) {
            return rejected(content, "content_too_small")
        }
        val crops = regions(bubble, content, width, height)
        var orders: List<MangaSeedSearchOrder>? = null
        var diagnosis = "region_leaked_to_roi"
        var observed = 0
        for ((index, crop) in crops.withIndex()) {
            val n = index + 1
            if (crop.width < 12 || crop.height < 12) return rejected(crop, "roi_too_small", n)
            val bg = timed(timing, { t,d -> t.backgroundNs += d }) { background(width, argb, crop, members, workspace.background) }
                ?: return rejected(crop, "no_light_background", n)
            if (bg.luminance < 72) return rejected(crop, "background_too_dark", n)
            val seeds = orders ?: timed(timing, { t,d -> t.seedNs += d }) {
                members.map { it.seedOrder(width) }
            }.also { orders = it }
            val grid = timed(timing, { t,d -> t.luminanceNs += d }) { Region(crop, width, argb, bg) }
            var best: EdgeTestResult? = null
            var strategy = ""
            var colorLeaked = false
            for (gradient in listOf(false, true)) {
                val radius = if (gradient) 225 else 165
                val floor = maxOf(40, if (gradient) bg.lowLuminance - 24 else bg.luminance - 110)
                val passable = timed(timing, { t,d -> t.candidateBuildNs += d }) {
                    BooleanArray(grid.light.size) { i -> grid.light[i] >= floor && grid.distance[i] <= radius * radius }
                }
                val starts = timed(timing, { t,d -> t.seedNs += d }) { seeds.mapNotNull { it.nearest(passable, crop) } }
                val color = timed(timing, { t,d -> t.floodNs += d }) {
                    grid.component(passable, starts, maxOf(24, content.width * content.height / 5), false)
                }
                if (starts.isNotEmpty()) observed = color.regionPixels
                if (color.mask == null) {
                    diagnosis = color.reason
                    if (color.reason in retryReasons) {
                        colorLeaked = true
                        best = null
                        break
                    }
                } else if (color.regionPixels > (best?.regionPixels ?: 0)) {
                    best = color
                    strategy = if (gradient) "_gradient" else ""
                }
            }
            val edge = timed(timing, { t,d -> t.edgeNs += d }) { grid.edges(bg.lowLuminance, seeds) }
            if (edge.regionPixels > observed) { observed = edge.regionPixels; diagnosis = edge.reason }
            if (edge.mask != null && (best == null || edge.regionPixels > (best.regionPixels * 1.05f).roundToInt())) {
                best = edge
                strategy = "_edge"
            }
            val region = best?.mask
            if (region == null) {
                if (n < crops.size && (colorLeaked || edge.reason in retryReasons)) continue
                return rejected(crop, diagnosis, n, observed)
            }
            val filled = timed(timing, { t,d -> t.fillNs += d }) { grid.solid(region) }
            return timed(timing, { t,d -> t.coverageAndCopyNs += d }) {
                val size = filled.count { it }
                var total = 0
                var covered = 0
                for (member in members) member.visit(crop) { x, y, _ ->
                    total++
                    if (filled[(y - crop.top) * crop.width + x - crop.left]) covered++
                }
                val coverage = if (total == 0) 0f else covered.toFloat() / total
                if (coverage < .72f) rejected(crop, "member_coverage_low", n, size, coverage) else {
                    var i = 0
                    for (y in crop.top until crop.bottom) for (x in crop.left until crop.right) {
                        if (filled[i++]) output[y * width + x] = true
                    }
                    val excess = (size.toFloat() / filled.size - .35f).coerceAtLeast(0f)
                    val score = (1f - excess / (.82f - .35f)).coerceIn(.1f,1f)
                    val status = "accepted" + strategy + if (n > 1) "_after_roi_expand" else ""
                    BubbleDiagnostic(crop, true, score, status, size, n, coverage)
                }
            }
        }
        return rejected(crops.last(), diagnosis, crops.size, observed)
    }

    internal fun analyzeEdgeRegionForTest(width: Int, height: Int, argb: IntArray, polygons: List<Polygon>,
        backgroundLuminance: Int, lowBackgroundLuminance: Int): EdgeTestResult {
        val light = backgroundLuminance
        val bg = BubbleBackgroundStatistics.Estimate(light, light, light, light, lowBackgroundLuminance)
        val grid = Region(IntRect(0, 0, width, height), width, argb, bg)
        return grid.edges(bg.lowLuminance, polygons.map { Footprint(it, width, height).seedOrder(width) })
    }

    internal fun estimateBubbleInterior(width: Int, height: Int, argb: IntArray, polygons: List<Polygon>,
        bubble: BubbleInput, output: BooleanArray, timing: BubbleTiming? = null,
        workspace: Workspace = Workspace()): BubbleDiagnostic {
        require(width > 0 && height > 0 && width.toLong() * height == argb.size.toLong() && argb.size == output.size)
        return estimate(width, height, argb, bubble,
            bubble.memberIndices.mapNotNull { polygons.getOrNull(it) }.map { Footprint(it, width, height) },
            output, workspace, timing)
    }

    fun analyze(width: Int, height: Int, argb: IntArray, probabilityTextMask: BooleanArray, polygons: List<Polygon>,
        bubbles: List<BubbleInput>): Analysis {
        require(width > 0 && height > 0 && width.toLong() * height == argb.size.toLong() && argb.size == probabilityTextMask.size)
        val shapes = polygons.map { Footprint(it, width, height) }
        val interior = BooleanArray(argb.size)
        val scratch = Workspace()
        val decisions = bubbles.map { bubble ->
            estimate(width, height, argb, bubble, bubble.memberIndices.mapNotNull(shapes::getOrNull), interior, scratch, null)
        }
        return Analysis(eraseText(width, height, argb, probabilityTextMask, shapes), interior, decisions)
    }
}

internal class MangaProbabilityMaskAccumulator(val width: Int, val height: Int) {
    private val merged = BooleanArray(width * height)

    fun merge(probabilityMap: Array<FloatArray>, scaleX: Float, scaleY: Float, offsetX: Int, offsetY: Int,
        threshold: Float, allowedQuads: List<DBPostprocessor.Quad>? = null) {
        val clip = allowedQuads?.map { q -> MangaMaskDebugAnalyzer.Polygon(listOf(q.p0, q.p1, q.p2, q.p3)
            .map { MangaMaskDebugAnalyzer.Point(it.x, it.y) }) }?.let { shape ->
            MangaMaskDebugAnalyzer.rasterizePolygons(width, height, shape)
        }
        for ((row, values) in probabilityMap.withIndex()) {
            val top = (offsetY + floor(row * scaleY).toInt()).coerceIn(0, height)
            val bottom = (offsetY + ceil((row + 1) * scaleY).toInt()).coerceIn(0, height)
            for (col in values.indices) {
                if (values[col] < threshold) continue
                val left = (offsetX + floor(col * scaleX).toInt()).coerceIn(0, width)
                val right = (offsetX + ceil((col + 1) * scaleX).toInt()).coerceIn(0, width)
                for (y in top until bottom) {
                    val start = width * y + left
                    val end = width * y + right
                    if (clip == null) merged.fill(true, start, end)
                    else for (i in start until end) if (clip[i]) merged[i] = true
                }
            }
        }
    }

    fun snapshot() = merged.copyOf()
}
