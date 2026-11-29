package dev.clickn.translate.overlay

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class VerticalSymbolDetectionTest {
    @Test fun ordinaryScriptsKeepTheirNativePlacementIncludingCombiningMarks() {
        for (text in listOf("国", "𠮷", "مَ", "が", "A", "。", "（")) {
            assertFalse(text, VerticalGlyphs(text).needsSymbolInkBounds(0))
        }
    }

    @Test fun colorFallbackAndKeycapSequencesUseTheirInkBounds() {
        for (text in listOf("👩🏽‍💻", "🇯🇵", "⌚", "1️⃣", "☀️", "❤️")) {
            assertTrue(text, VerticalGlyphs(text).needsSymbolInkBounds(0))
        }
    }
}
