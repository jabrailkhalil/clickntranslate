package dev.clickn.translate.ocr

import dev.clickn.translate.ocr.BubbleClusterer.IntRect
import dev.clickn.translate.ocr.BubbleSegmentationPostprocessor.Detection
import dev.clickn.translate.ocr.BubbleSegmentationPostprocessor.InstanceMask
import kotlin.math.ceil
import kotlin.math.floor

internal object BubbleMaskAssociator {
    data class OcrGroup(val contentBounds: IntRect, val memberBounds: List<IntRect>)

    enum class Reason {
        MATCHED_CENTER_AND_COVERAGE,
        MATCHED_COVERAGE,
        UNMATCHED_NO_MODEL_BUBBLE,
        UNMATCHED_LOW_COVERAGE,
        UNMATCHED_AMBIGUOUS,
    }

    data class Association(
        val ocrGroupIndex: Int,
        val modelBubbleIndex: Int?,
        val reason: Reason,
        val score: Float,
        val memberMaskCoverage: Float,
        val contentBoxCoverage: Float,
        val centerInsideMask: Boolean,
    ) {
        val matched: Boolean get() = modelBubbleIndex != null
    }

    fun associate(
        width: Int,
        height: Int,
        modelBubbles: List<Detection>,
        instanceMasks: List<InstanceMask>,
        ocrGroups: List<OcrGroup>,
    ): List<Association> {
        require(width > 0 && height > 0 && modelBubbles.size == instanceMasks.size)
        if (ocrGroups.isEmpty()) return emptyList()
        val boxes = modelBubbles.map { box ->
            IntRect(
                floor(box.left).toInt(), floor(box.top).toInt(),
                ceil(box.right).toInt(), ceil(box.bottom).toInt(),
            ).clipped(width, height)
        }

        return ocrGroups.mapIndexed { index, group ->
            fun noCandidate() = Association(index, null, Reason.UNMATCHED_NO_MODEL_BUBBLE, 0f, 0f, 0f, false)
            val content = group.contentBounds.clipped(width, height)
            if (content == null || boxes.isEmpty()) return@mapIndexed noCandidate()
            val members = when {
                group.memberBounds.isEmpty() -> listOf(content)
                group.memberBounds.size == 1 && group.memberBounds[0] === content -> group.memberBounds
                else -> group.memberBounds.mapNotNull { it.clipped(width, height) }
            }
            val memberArea = members.sumOf { it.area() }
            if (memberArea <= 0L) return@mapIndexed noCandidate()
            val contentArea = content.area().toFloat()
            val x = content.left + (content.width - 1) / 2
            val y = content.top + (content.height - 1) / 2
            var best: Association? = null
            var second: Association? = null
            var rejected: Association? = null
            for (model in boxes.indices) {
                val box = boxes[model] ?: continue
                val centerInBox = x >= box.left && x < box.right && y >= box.top && y < box.bottom
                val boxCoverage = content.overlap(box) / contentArea
                if (!centerInBox && boxCoverage < 0.25f) continue

                val mask = instanceMasks[model]
                var hits = 0L
                for (member in members) hits += mask.coveredPixels(member, box)
                val coverage = hits.toFloat() / memberArea
                val center = centerInBox && mask.contains(x, y)
                val score = coverage * 0.55f + boxCoverage * 0.2f + (if (center) 0.2f else 0f) +
                    modelBubbles[model].confidence.coerceIn(0f, 1f) * 0.05f
                val reason = when {
                    center && coverage >= 0.50f && boxCoverage >= 0.45f -> Reason.MATCHED_CENTER_AND_COVERAGE
                    coverage >= 0.78f && boxCoverage >= 0.65f -> Reason.MATCHED_COVERAGE
                    else -> Reason.UNMATCHED_LOW_COVERAGE
                }
                if (reason == Reason.UNMATCHED_LOW_COVERAGE) {
                    if (best == null && (rejected == null || score.compareTo(rejected.score) > 0)) {
                        rejected = Association(index, null, reason, score, coverage, boxCoverage, center)
                    }
                    continue
                }
                if (second != null && score.compareTo(second.score) <= 0) continue
                val candidate = Association(
                    index, model, reason,
                    score, coverage, boxCoverage, center,
                )
                if (best == null || score.compareTo(best.score) > 0) {
                    second = best
                    best = candidate
                } else {
                    second = candidate
                }
            }
            when {
                best == null -> rejected ?: noCandidate()
                second != null && best.centerInsideMask == second.centerInsideMask && best.score - second.score <= 0.04f ->
                    best.copy(modelBubbleIndex = null, reason = Reason.UNMATCHED_AMBIGUOUS)
                else -> best
            }
        }
    }

    private fun IntRect.clipped(width: Int, height: Int): IntRect? {
        val l = maxOf(0, left)
        val t = maxOf(0, top)
        val r = minOf(width, right)
        val b = minOf(height, bottom)
        if (l >= r || t >= b) return null
        return if (l == left && t == top && r == right && b == bottom) this else IntRect(l, t, r, b)
    }

    private fun IntRect.area(): Long = width.toLong() * height

    private fun IntRect.overlap(other: IntRect): Long {
        val w = minOf(right, other.right) - maxOf(left, other.left)
        val h = minOf(bottom, other.bottom) - maxOf(top, other.top)
        return if (w > 0 && h > 0) w.toLong() * h else 0L
    }

    private fun InstanceMask.coveredPixels(member: IntRect, box: IntRect): Int {
        val startX = maxOf(member.left, box.left, left)
        val endX = minOf(member.right, box.right, right)
        val startY = maxOf(member.top, box.top, top)
        val endY = minOf(member.bottom, box.bottom, bottom)
        if (startX >= endX || startY >= endY) return 0
        var count = 0
        var row = (startY - top) * width + (startX - left)
        for (y in startY until endY) {
            val end = row + (endX - startX)
            for (i in row until end) if (pixels[i]) count++
            row += width
        }
        return count
    }
}
