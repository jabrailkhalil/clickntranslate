package dev.clickn.translate.overlay

import org.junit.Assert.*
import org.junit.Test

class FloatingTranslationsTest {
    @Test fun eachPendingRowBecomesCorrectableOnlyOnItsOwnFinalIncludingAnUnchangedLastToken() {
        val rows = FloatingTranslations()
        rows.replace(listOf("A" to "…", "B" to "…"), true)
        assertTrue(rows.update(0, "one", AdaptiveTextLayoutPhase.STREAMING))
        assertNull(rows.correctable(0))
        assertTrue(rows.update(0, "one", AdaptiveTextLayoutPhase.FINAL))
        assertEquals("A" to "one", rows.correctable(0))
        assertNull(rows.correctable(1))
        assertEquals(AdaptiveTextLayoutPhase.STREAMING, rows.phase())
        assertFalse(rows.update(0, "late", AdaptiveTextLayoutPhase.STREAMING))
        assertTrue(rows.update(1, "two", AdaptiveTextLayoutPhase.FINAL))
        assertFalse(rows.update(1, "two", AdaptiveTextLayoutPhase.FINAL))
        assertEquals(AdaptiveTextLayoutPhase.FINAL, rows.phase())
    }
    @Test fun correctionUpdatesAllObservedCopiesAndReplacingTheHostForgetsOldIndices() {
        val rows = FloatingTranslations()
        rows.replace(listOf("Same" to "…", "Other" to "…", "Same" to "…"), true)
        assertTrue(rows.correct("Same", "Source", "Translation"))
        assertEquals("Source" to "Translation", rows.correctable(2))
        assertNull(rows.correctable(1))
        rows.replace(listOf("New" to "Result"), false)
        assertFalse(rows.update(2, "stale", AdaptiveTextLayoutPhase.FINAL))
        assertEquals(listOf("New" to "Result"), rows.pairs)
    }
}
