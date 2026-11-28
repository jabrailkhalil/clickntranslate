package dev.clickn.translate.ocr

import dev.clickn.translate.ocr.BubbleClusterer.IntRect
import dev.clickn.translate.ocr.MangaBubbleDetectionPostprocessor.Detection
import dev.clickn.translate.ocr.MangaBubbleDetectionPostprocessor.Kind
import dev.clickn.translate.ocr.MangaOcrBubbleGroupingPolicy.Entry
import dev.clickn.translate.ocr.MangaTextEvidenceMatcher.EntryAssignment
import kotlin.math.ceil
import kotlin.math.floor

internal object MangaOcrTextEvidencePolicy {
    internal const val MIN_LINE_ARTIFACT_ASPECT_RATIO: Float = 8f

    data class Result(
        val entries: List<Entry>,
        val droppedIndices: List<Int>,
        val textSupportedEntryIndices: Set<Int>,
        val assignments: List<EntryAssignment>,
        val unassignedTextBubbleDetectionIndices: Set<Int>,
        val duplicateCropEntryIndices: Set<Int>,
    )

    fun filter(entries: List<Entry>, textDetections: List<Detection>, evidenceAvailable: Boolean): Result {
        if (!evidenceAvailable) return Result(entries, emptyList(), emptySet(), emptyList(), emptySet(), emptySet())

        val assignments = MangaTextEvidenceMatcher.assignTextBubbleDetections(entries, textDetections)
        val supported = linkedSetOf<Int>()
        val unassigned = textDetections.indices.filterTo(linkedSetOf()) { textDetections[it].kind == Kind.TEXT_BUBBLE }
        val extents = arrayOfNulls<IntRect>(entries.size)
        for (match in assignments) {
            val index = match.entryIndex
            unassigned.remove(match.detectionIndex)
            val current = extents[index] ?: entries[index].bubble.contentRect
            val box = textDetections[match.detectionIndex]
            extents[index] = IntRect(
                minOf(current.left, floor(box.left).toInt().coerceAtLeast(0)),
                minOf(current.top, floor(box.top).toInt().coerceAtLeast(0)),
                maxOf(current.right, ceil(box.right).toInt().coerceAtLeast(0)),
                maxOf(current.bottom, ceil(box.bottom).toInt().coerceAtLeast(0)),
            )
        }

        val resultIndices = IntArray(entries.size)
        val kept = ArrayList<Entry>(entries.size)
        val dropped = ArrayList<Int>()
        val byCrop = linkedMapOf<IntRect, MutableList<Int>>()
        for ((index, entry) in entries.withIndex()) {
            val bubble = entry.bubble
            val content = bubble.contentRect
            val nearLine = maxOf(content.width, content.height).toFloat() /
                minOf(content.width, content.height).coerceAtLeast(1) >= MIN_LINE_ARTIFACT_ASPECT_RATIO
            if (entry.guidedSource == BubbleModelRegrouper.Source.LEGACY_FALLBACK &&
                entry.regionGranularity != TextRegionGranularity.FREE_TEXT &&
                bubble.memberIndices.size == 1 && nearLine) {
                dropped.add(index)
                continue
            }
            val result = if (entry.guidedSource == BubbleModelRegrouper.Source.MODEL) {
                val bounds = extents[index] ?: content
                if (bounds == bubble.rect && bounds == content) entry else entry.copy(bubble = bubble.copy(
                    rect = bounds, contentRect = bounds,
                ))
            } else entry
            byCrop.getOrPut(result.bubble.rect) { ArrayList() }.add(kept.size)
            resultIndices[index] = kept.size
            if (extents[index] != null) supported.add(kept.size)
            kept.add(result)
        }
        val duplicates = linkedSetOf<Int>()
        for (indices in byCrop.values) if (indices.size > 1) duplicates.addAll(indices)
        val reportedAssignments = if (dropped.isEmpty()) assignments else assignments.map { match ->
            val index = resultIndices[match.entryIndex]
            if (index == match.entryIndex) match else match.copy(entryIndex = index)
        }
        return Result(kept, dropped, supported, reportedAssignments, unassigned, duplicates)
    }
}
