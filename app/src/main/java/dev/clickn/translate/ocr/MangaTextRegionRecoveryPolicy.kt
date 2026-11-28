package dev.clickn.translate.ocr

import dev.clickn.translate.ocr.BubbleClusterer.Bubble
import dev.clickn.translate.ocr.BubbleClusterer.IntRect
import dev.clickn.translate.ocr.MangaBubbleDetectionPostprocessor.Detection
import dev.clickn.translate.ocr.MangaBubbleDetectionPostprocessor.Kind
import dev.clickn.translate.ocr.MangaOcrBubbleGroupingPolicy.Entry
import dev.clickn.translate.ocr.MangaTextEvidenceMatcher.EntryAssignment
import kotlin.math.ceil
import kotlin.math.floor

internal object MangaTextRegionRecoveryPolicy {
    data class Result(
        val evidence: MangaOcrTextEvidencePolicy.Result,
        val recoveredDetectionIndices: List<Int>,
        val skippedDetectionIndices: List<Int>,
    )

    fun recover(
        evidence: MangaOcrTextEvidencePolicy.Result,
        textDetections: List<Detection>,
        imageWidth: Int,
        imageHeight: Int,
    ): Result {
        require(imageWidth > 0 && imageHeight > 0)
        val pending = evidence.unassignedTextBubbleDetectionIndices
        if (pending.isEmpty()) return Result(evidence, emptyList(), emptyList())
        val additions = ArrayList<Entry>()
        val recovered = ArrayList<Int>()
        val skipped = ArrayList<Int>()
        val order = pending.sortedWith(compareByDescending<Int> {
            textDetections.getOrNull(it)?.confidence ?: -1f
        }.thenBy { it })
        for (index in order) {
            val d = textDetections.getOrNull(index)
            val bounds = d?.let { crop(it, imageWidth, imageHeight) }
            if (bounds == null || evidence.entries.any { duplicate(bounds, it.bubble.contentRect) } ||
                additions.any { duplicate(bounds, it.bubble.contentRect) }) {
                skipped.add(index)
                continue
            }
            recovered.add(index)
            additions.add(Entry(Bubble(bounds, bounds, emptyList()), null, null))
        }
        if (additions.isEmpty()) return Result(evidence, emptyList(), skipped)
        val supported = evidence.textSupportedEntryIndices.toMutableSet()
        val assignments = ArrayList<EntryAssignment>(evidence.assignments.size + recovered.size)
        val remaining = pending.toMutableSet()
        assignments.addAll(evidence.assignments)
        for ((offset, index) in recovered.withIndex()) {
            val entry = evidence.entries.size + offset
            supported.add(entry)
            assignments.add(EntryAssignment(index, entry, 1f, 1f, 0.0))
            remaining.remove(index)
        }
        return Result(evidence.copy(
            entries = evidence.entries + additions,
            textSupportedEntryIndices = supported,
            assignments = assignments,
            unassignedTextBubbleDetectionIndices = remaining,
        ), recovered, skipped)
    }

    private fun crop(d: Detection, width: Int, height: Int): IntRect? {
        if (d.kind != Kind.TEXT_BUBBLE || !d.confidence.isFinite() ||
            d.confidence < MangaBubbleDetectionPostprocessor.DEFAULT_CONFIDENCE_THRESHOLD ||
            !d.left.isFinite() || !d.right.isFinite() || !d.top.isFinite() || !d.bottom.isFinite()) return null
        val l = floor(d.left).toInt().coerceIn(0, width)
        val t = floor(d.top).toInt().coerceIn(0, height)
        val r = ceil(d.right).toInt().coerceIn(0, width)
        val b = ceil(d.bottom).toInt().coerceIn(0, height)
        return if (r - l >= 4 && b - t >= 4) IntRect(l, t, r, b) else null
    }

    private fun duplicate(a: IntRect, b: IntRect): Boolean {
        val width = minOf(a.right, b.right) - maxOf(a.left, b.left)
        val height = minOf(a.bottom, b.bottom) - maxOf(a.top, b.top)
        if (width <= 0 || height <= 0) return false
        val smaller = minOf(a.width.toFloat() * a.height, b.width.toFloat() * b.height)
        return width.toFloat() * height / smaller >= 0.35f
    }
}
