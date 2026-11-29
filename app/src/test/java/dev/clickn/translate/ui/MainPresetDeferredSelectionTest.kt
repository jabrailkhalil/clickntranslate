package dev.clickn.translate.ui

import dev.clickn.translate.data.TranslationPreset
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class MainPresetDeferredSelectionTest {
    @Test fun emptyRemovedAndActivePresetsAreIgnoredUntilThereIsAnActionableSelection() {
        val old = TranslationPreset("custom", "First")
        val updated = old.copy(name = "Updated", model = "new-model")
        val selected = mutableListOf<TranslationPreset>()
        var blocked = 0
        fun settle(presets: List<TranslationPreset>, active: String, ready: Map<String, List<TranslationPresetModelIssue>>?) =
            selectSettledPreset(0, presets, active, ready, { selected += it }, { blocked++ })
        settle(emptyList(), "", null)
        settle(listOf(old), old.id, null)
        assertTrue(selected.isEmpty())
        assertEquals(0, blocked)
        settle(listOf(updated), "", null)
        assertEquals(1, blocked)
        settle(listOf(updated), "", mapOf(updated.id to emptyList()))
        assertEquals(listOf(updated), selected)
    }

    @Test fun requestedPresetIsReachableAlongTheShortestValidPathEvenAtEitherBoundary() {
        val last = Int.MAX_VALUE - 1
        for (count in 2..14) for (page in listOf(0, 1, 2, 1000, last - 2, last - 1, last)) {
            for (target in 0 until count) {
                val actual = presetCarouselNearestPage(page, count, target)
                assertTrue(actual in 0..last)
                assertEquals(target, presetCarouselItemIndex(actual, count))
                val neighborhood = (-(count.toLong())..count.toLong())
                    .map { page.toLong() + it }
                    .filter { it in 0L..last.toLong() && it % count == target.toLong() }
                assertEquals(neighborhood.minOf { kotlin.math.abs(it - page) }, kotlin.math.abs(actual.toLong() - page))
            }
        }
    }
}
