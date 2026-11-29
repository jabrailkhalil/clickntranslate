package dev.clickn.translate.overlay

import org.junit.Assert.assertEquals
import org.junit.Test

class VerticalGlyphColumnTest {
    @Test fun combiningMarksJoinersAndNewlinesKeepTheirCellsAcrossWraps() {
        fun columns(text: String, cap: Int): List<List<String>> {
            val glyphs = VerticalGlyphs(text)
            val result = mutableListOf<List<String>>()
            glyphs.columns(cap) { a, b -> result.add((a until b).map { text.substring(glyphs.start(it), glyphs.end(it)) }) }
            return result
        }
        assertEquals(listOf(listOf("مَ", "が"), listOf("👩🏽‍💻", "🇯🇵"), listOf("🇺🇸")), columns("مَが👩🏽‍💻🇯🇵🇺🇸", 2))
        assertEquals(listOf(listOf("甲"), emptyList(), listOf("乙")), columns("甲\r\n\n乙", 4))
    }
}
