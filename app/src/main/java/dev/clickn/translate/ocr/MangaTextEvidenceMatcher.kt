package dev.clickn.translate.ocr

import dev.clickn.translate.ocr.BubbleClusterer.IntRect
import dev.clickn.translate.ocr.MangaBubbleDetectionPostprocessor.Detection
import dev.clickn.translate.ocr.MangaBubbleDetectionPostprocessor.Kind

internal object MangaTextEvidenceMatcher {
    internal const val MIN_BOUNDS_COVERAGE: Float = 0.35f

    enum class MemberAction { KEEP, KEEP_KIND_CONFLICT, KEEP_AMBIGUOUS_INSIDE_BUBBLE, KEEP_FREE_TEXT }

    data class MemberDecision(
        val memberIndex: Int,
        val action: MemberAction,
        val textBubbleDetectionIndices: List<Int>,
        val textFreeDetectionIndices: List<Int>,
    )

    data class EntryAssignment(
        val detectionIndex: Int,
        val entryIndex: Int,
        val detectionCoverage: Float,
        val entryCoverage: Float,
        val expansionArea: Double,
    )

    fun classifyMembers(
        memberBounds: List<IntRect>,
        bubbleDetections: List<Detection>,
        textDetections: List<Detection>,
        modelByMember: List<Int?>,
    ): List<MemberDecision> {
        require(memberBounds.size == modelByMember.size)
        return memberBounds.mapIndexed { index, bounds ->
            var speech: MutableList<Int>? = null
            var free: MutableList<Int>? = null
            for ((detectionIndex, box) in textDetections.withIndex()) {
                if (box.kind == Kind.BUBBLE || !overlapsEither(bounds, box)) continue
                if (box.kind == Kind.TEXT_BUBBLE) {
                    if (speech == null) speech = ArrayList()
                    speech.add(detectionIndex)
                } else {
                    if (free == null) free = ArrayList()
                    free.add(detectionIndex)
                }
            }
            val model = modelByMember[index]
            val action = when {
                free == null -> MemberAction.KEEP
                speech != null -> MemberAction.KEEP_KIND_CONFLICT
                model != null && model in bubbleDetections.indices -> MemberAction.KEEP_AMBIGUOUS_INSIDE_BUBBLE
                bubbleDetections.any { it.kind == Kind.BUBBLE && overlapsEither(bounds, it) } ->
                    MemberAction.KEEP_AMBIGUOUS_INSIDE_BUBBLE
                else -> MemberAction.KEEP_FREE_TEXT
            }
            MemberDecision(index, action, speech.orEmpty(), free.orEmpty())
        }
    }

    fun assignTextBubbleDetections(
        entries: List<MangaOcrBubbleGroupingPolicy.Entry>,
        textDetections: List<Detection>,
    ): List<EntryAssignment> {
        val assignments = ArrayList<EntryAssignment>()
        for ((index, detection) in textDetections.withIndex()) {
            if (detection.kind != Kind.TEXT_BUBBLE) continue
            val area = detection.area()
            var best: EntryAssignment? = null
            for ((entryIndex, entry) in entries.withIndex()) {
                if (entry.guidedSource != BubbleModelRegrouper.Source.MODEL) continue
                val bounds = entry.bubble.contentRect
                val overlap = overlapArea(bounds, detection)
                val detectionCoverage = overlap / area
                val entryCoverage = overlap / bounds.area()
                if (!(detectionCoverage >= MIN_BOUNDS_COVERAGE || entryCoverage >= MIN_BOUNDS_COVERAGE ||
                        centerInDetection(bounds, detection) || centerInBounds(bounds, detection))) continue
                val unionWidth = maxOf(bounds.right.toFloat(), detection.right) - minOf(bounds.left.toFloat(), detection.left)
                val unionHeight = maxOf(bounds.bottom.toFloat(), detection.bottom) - minOf(bounds.top.toFloat(), detection.top)
                val expansion = unionWidth.toDouble() * unionHeight - bounds.width.toDouble() * bounds.height
                if (best == null || detectionCoverage > best.detectionCoverage ||
                    detectionCoverage == best.detectionCoverage && (entryCoverage > best.entryCoverage ||
                        entryCoverage == best.entryCoverage && expansion < best.expansionArea)) {
                    best = EntryAssignment(index, entryIndex, detectionCoverage, entryCoverage, expansion)
                }
            }
            if (best != null) assignments.add(best)
        }
        return assignments
    }

    fun supports(bounds: IntRect, detection: Detection): Boolean =
        centerInDetection(bounds, detection) || overlapArea(bounds, detection) / bounds.area() >= MIN_BOUNDS_COVERAGE

    private fun overlapsEither(bounds: IntRect, detection: Detection): Boolean {
        if (centerInBounds(bounds, detection) || centerInDetection(bounds, detection)) return true
        val overlap = overlapArea(bounds, detection)
        return overlap / bounds.area() >= MIN_BOUNDS_COVERAGE || overlap / detection.area() >= MIN_BOUNDS_COVERAGE
    }

    private fun IntRect.area(): Float = (width.toFloat() * height).coerceAtLeast(1f)

    private fun Detection.area(): Float = ((right - left) * (bottom - top)).coerceAtLeast(1f)

    private fun centerInDetection(bounds: IntRect, detection: Detection): Boolean {
        val x = (bounds.left + bounds.right) * 0.5f
        val y = (bounds.top + bounds.bottom) * 0.5f
        return x >= detection.left && x < detection.right && y >= detection.top && y < detection.bottom
    }

    private fun centerInBounds(bounds: IntRect, detection: Detection): Boolean {
        val x = (detection.left + detection.right) * 0.5f
        val y = (detection.top + detection.bottom) * 0.5f
        return x >= bounds.left && x < bounds.right && y >= bounds.top && y < bounds.bottom
    }

    private fun overlapArea(bounds: IntRect, detection: Detection): Float {
        val width = (minOf(bounds.right.toFloat(), detection.right) - maxOf(bounds.left.toFloat(), detection.left)).coerceAtLeast(0f)
        val height = (minOf(bounds.bottom.toFloat(), detection.bottom) - maxOf(bounds.top.toFloat(), detection.top)).coerceAtLeast(0f)
        return width * height
    }
}
