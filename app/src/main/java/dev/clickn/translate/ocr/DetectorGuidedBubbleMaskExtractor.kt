package dev.clickn.translate.ocr

import dev.clickn.translate.ocr.BubbleClusterer.IntRect
import dev.clickn.translate.ocr.BubbleSegmentationPostprocessor.InstanceMask
import dev.clickn.translate.ocr.MangaMaskDebugAnalyzer.BubbleDiagnostic
import dev.clickn.translate.ocr.MangaMaskDebugAnalyzer.Polygon
import kotlin.math.ceil
import kotlin.math.floor
import kotlin.math.roundToInt

/** Associate OCR polygons with model boxes, then extract one bounded component per box. */
internal object DetectorGuidedBubbleMaskExtractor {
    data class Timing(
        val totalUs: Long = 0, val assignmentUs: Long = 0, val estimateTotalUs: Long = 0,
        val backgroundUs: Long = 0, val luminanceUs: Long = 0, val candidateBuildUs: Long = 0,
        val seedUs: Long = 0, val floodUs: Long = 0, val edgeUs: Long = 0, val fillUs: Long = 0,
        val coverageAndCopyUs: Long = 0, val ellipseFallbackUs: Long = 0, val maskIoUs: Long = 0,
        val otherUs: Long = 0, val estimateCalls: Int = 0, val ellipseFallbackCalls: Int = 0,
    )
    data class Decision(val detectionIndex: Int, val memberIndices: List<Int>, val diagnostic: BubbleDiagnostic) {
        val accepted get() = diagnostic.accepted
        val shapeMaskQuality get() = BubbleShapeMaskQuality.fromDetectorDecision(accepted, diagnostic.reason)
    }
    data class Result(
        val detections: List<BubbleSegmentationPostprocessor.Detection>,
        val instanceMasks: List<InstanceMask>, val memberDetectionIndices: List<Int?>,
        val unionMask: BooleanArray, val decisions: List<Decision>, val durationMs: Long,
        val timing: Timing = Timing(),
    ) { val acceptedCount get() = decisions.count { it.accepted } }

    private fun IntRect.clip(w: Int, h: Int) = IntRect(
        left.coerceIn(0, w), top.coerceIn(0, h), right.coerceIn(0, w), bottom.coerceIn(0, h)
    )

    private fun IntRect.search(w: Int, h: Int, retry: Boolean): IntRect {
        val base = (minOf(width, height) * 0.05f).roundToInt().coerceIn(4, 24)
        val gap = if (retry) 2 * base else base
        return IntRect(left - gap, top - gap, right + gap, bottom + gap).clip(w, h)
    }

    private fun selectBox(p: IntRect, boxes: List<IntRect>, detections: List<MangaBubbleDetectionPostprocessor.Detection>): Int? {
        if (p.width <= 0 || p.height <= 0) return null
        val cx = p.left + p.width / 2
        val cy = p.top + p.height / 2
        val area = p.width.toLong() * p.height
        var best: Int? = null
        var score = Float.NEGATIVE_INFINITY
        for ((i, box) in boxes.withIndex()) {
            val dx = (minOf(p.right, box.right) - maxOf(p.left, box.left)).coerceAtLeast(0)
            val dy = (minOf(p.bottom, box.bottom) - maxOf(p.top, box.top)).coerceAtLeast(0)
            val overlap = (dx.toLong() * dy).toFloat() / area
            val inside = cx in box.left until box.right && cy in box.top until box.bottom
            if (!inside && overlap < 0.35f) continue
            val rank = (if (inside) 2f else 0f) + overlap + detections[i].confidence * 0.05f
            if (best == null || rank > score) {
                best = i
                score = rank
            }
        }
        return best
    }

    fun extract(
        width: Int, height: Int, argb: IntArray, polygons: List<Polygon>,
        boxDetections: List<MangaBubbleDetectionPostprocessor.Detection>,
    ): Result {
        val started = System.nanoTime()
        require(width > 0 && height > 0 && width.toLong() * height == argb.size.toLong())
        val detectors = boxDetections.map {
            BubbleSegmentationPostprocessor.Detection(it.confidence, it.left, it.top, it.right, it.bottom, FloatArray(0))
        }
        val boxes = boxDetections.map {
            IntRect(floor(it.left).toInt(), floor(it.top).toInt(), ceil(it.right).toInt(), ceil(it.bottom).toInt()).clip(width, height)
        }
        val bounds = polygons.map { it.bounds }
        val assignmentStart = System.nanoTime()
        val members = List(boxes.size) { mutableListOf<Int>() }
        val owners = bounds.mapIndexed { i, box ->
            selectBox(box.clip(width, height), boxes, boxDetections)?.also { members[it].add(i) }
        }
        val assign = System.nanoTime() - assignmentStart
        val scratch = BooleanArray(argb.size)
        val output = BooleanArray(argb.size)
        val workspace = MangaMaskDebugAnalyzer.Workspace()
        val inner = MangaMaskDebugAnalyzer.BubbleTiming()
        val decisions = ArrayList<Decision>(boxes.size)
        val masks = ArrayList<InstanceMask>(boxes.size)
        var estimating = 0L
        var fallback = 0L
        var copying = 0L
        var analyzed = 0
        var retried = 0
        for ((i, box) in boxes.withIndex()) {
            val associated = members[i]
            var mask = InstanceMask(box.left, box.top, 0, 0, BooleanArray(0))
            var diagnostic = BubbleDiagnostic(box, false, 0f, "detector_no_ocr_members", 0)
            if (associated.isNotEmpty()) {
                val content = IntRect(associated.minOf { bounds[it].left }, associated.minOf { bounds[it].top },
                    associated.maxOf { bounds[it].right }, associated.maxOf { bounds[it].bottom })
                val input = MangaMaskDebugAnalyzer.BubbleInput(content, associated, box.search(width, height, false),
                    box.search(width, height, true), useExactSearchBounds = true)
                val t = System.nanoTime()
                diagnostic = MangaMaskDebugAnalyzer.estimateBubbleInterior(width, height, argb, polygons, input, scratch, inner, workspace)
                estimating += System.nanoTime() - t
                analyzed++
                val captureStart = System.nanoTime()
                val region = diagnostic.roi.clip(width, height)
                val cropped = if (diagnostic.accepted) BooleanArray(region.width * region.height) else null
                for (y in region.top until region.bottom) {
                    val begin = y * width + region.left
                    if (cropped != null) {
                        val offset = (y - region.top) * region.width
                        for (x in 0 until region.width) if (scratch[begin + x]) {
                            cropped[offset + x] = true
                            output[begin + x] = true
                        }
                    }
                    scratch.fill(false, begin, begin + region.width)
                }
                copying += System.nanoTime() - captureStart
                if (cropped == null) {
                    retried++
                    val fallbackStart = System.nanoTime()
                    val ellipse = if (diagnostic.reason in leaks) ellipse(box, associated, polygons) else null
                    fallback += System.nanoTime() - fallbackStart
                    if (ellipse != null) {
                        val copyStart = System.nanoTime()
                        mask = ellipse.mask
                        for (y in 0 until mask.height) {
                            val offset = (mask.top + y) * width + mask.left
                            for (x in 0 until mask.width) if (mask.pixels[y * mask.width + x]) output[offset + x] = true
                        }
                        copying += System.nanoTime() - copyStart
                        diagnostic = diagnostic.copy(roi = box, accepted = true, confidence = detectors[i].confidence * ellipse.coverage,
                            reason = "accepted_ellipse_fallback", regionPixels = ellipse.count, memberCoverage = ellipse.coverage)
                    }
                } else {
                    mask = InstanceMask(region.left, region.top, region.width, region.height, cropped)
                }
            }
            decisions.add(Decision(i, associated, diagnostic))
            masks.add(mask)
        }
        val elapsed = System.nanoTime() - started
        val timing = Timing(totalUs = elapsed / 1000, assignmentUs = assign / 1000, estimateTotalUs = estimating / 1000,
            backgroundUs = inner.backgroundNs / 1000, luminanceUs = inner.luminanceNs / 1000, candidateBuildUs = inner.candidateBuildNs / 1000,
            seedUs = inner.seedNs / 1000, floodUs = inner.floodNs / 1000, edgeUs = inner.edgeNs / 1000, fillUs = inner.fillNs / 1000,
            coverageAndCopyUs = inner.coverageAndCopyNs / 1000, ellipseFallbackUs = fallback / 1000, maskIoUs = copying / 1000,
            otherUs = (elapsed - estimating - copying - fallback - assign).coerceAtLeast(0L) / 1000,
            estimateCalls = analyzed, ellipseFallbackCalls = retried)
        return Result(detectors, masks, owners, output, decisions, elapsed / 1_000_000, timing)
    }

    private val leaks = setOf("region_leaked_to_roi", "region_too_large", "edge_region_leaked", "edge_region_too_large")
    private data class Ellipse(val mask: InstanceMask, val count: Int, val coverage: Float)

    private fun ellipse(box: IntRect, members: List<Int>, polygons: List<Polygon>): Ellipse? {
        if (box.width <= 0 || box.height <= 0) return null
        val inset = minOf(7, (minOf(box.width, box.height) - 2).coerceAtLeast(0) / 2)
        val rx = maxOf(1f, box.width / 2f - inset)
        val ry = maxOf(1f, box.height / 2f - inset)
        val cx = box.width / 2f
        val cy = box.height / 2f
        val x2 = FloatArray(box.width) { x -> val dx = (x + 0.5f - cx) / rx; dx * dx }
        val pixels = BooleanArray(box.width * box.height)
        var count = 0
        for (y in 0 until box.height) {
            val dy = (y + 0.5f - cy) / ry
            val yy = dy * dy
            for (x in x2.indices) if (x2[x] + yy <= 1f) {
                pixels[y * box.width + x] = true
                count++
            }
        }
        val mask = InstanceMask(box.left, box.top, box.width, box.height, pixels)
        var tested = 0L
        var covered = 0L
        for (i in members) {
            val polygon = polygons[i]
            val p = polygon.bounds
            for (y in maxOf(box.top, p.top) until minOf(box.bottom, p.bottom)) {
                for (x in maxOf(box.left, p.left) until minOf(box.right, p.right)) {
                    if (MangaMaskDebugAnalyzer.pointInPolygon(x + 0.5f, y + 0.5f, polygon.points)) {
                        tested++
                        if (mask.contains(x, y)) covered++
                    }
                }
            }
        }
        if (tested == 0L) return null
        val coverage = covered.toFloat() / tested
        return if (coverage >= 0.72f) Ellipse(mask, count, coverage) else null
    }
}
