package dev.clickn.translate.ocr

import dev.clickn.translate.ocr.BubbleClusterer.Bubble
import dev.clickn.translate.ocr.BubbleClusterer.IntRect

internal object MangaOcrBubbleGroupingPolicy {
    enum class Source { DETECTOR_GUIDED, LEGACY }

    data class Selection(val entries: List<Entry>, val source: Source) {
        val bubbles: List<Bubble> get() = entries.map { it.bubble }
    }

    data class Entry(
        val bubble: Bubble,
        val guidedSource: BubbleModelRegrouper.Source?,
        val modelBubbleIndex: Int?,
        val regionGranularity: TextRegionGranularity = TextRegionGranularity.BUBBLE,
        val paragraphRegrouped: Boolean = false,
    )

    fun select(
        legacyBubbles: List<Bubble>,
        guidedGroups: List<BubbleModelRegrouper.Group>,
        memberCount: Int,
        enabled: Boolean,
        excludedMemberIndices: Set<Int> = emptySet(),
        freeTextMemberIndices: Set<Int> = emptySet(),
    ): Selection {
        fun legacy() = Selection(legacyBubbles.map { Entry(it, null, null) }, Source.LEGACY)
        if (!enabled || memberCount <= 0) return legacy()
        val range = 0 until memberCount
        if (excludedMemberIndices.any { it !in range } || freeTextMemberIndices.any { it !in range }) return legacy()
        if (excludedMemberIndices.isEmpty() && freeTextMemberIndices.isEmpty() &&
            guidedGroups.none { it.source == BubbleModelRegrouper.Source.MODEL }) return legacy()

        val seen = BooleanArray(memberCount)
        var accounted = excludedMemberIndices.size
        for (i in excludedMemberIndices) seen[i] = true
        for (group in guidedGroups) {
            if (group.memberIndices.isEmpty() || !group.cropBounds.hasArea() || !group.contentBounds.hasArea()) return legacy()
            for (i in group.memberIndices) {
                if (i !in range || seen[i]) return legacy()
                seen[i] = true
                accounted++
            }
        }
        if (accounted != memberCount) return legacy()

        val entries = guidedGroups.map { group ->
            val free = group.source == BubbleModelRegrouper.Source.LEGACY_FALLBACK && group.memberIndices.all(freeTextMemberIndices::contains)
            Entry(
                Bubble(group.cropBounds, group.contentBounds, group.memberIndices),
                group.source,
                group.modelBubbleIndex,
                if (free) TextRegionGranularity.FREE_TEXT else TextRegionGranularity.BUBBLE,
            )
        }
        return Selection(entries, Source.DETECTOR_GUIDED)
    }

    private fun IntRect.hasArea(): Boolean = left < right && top < bottom
}
