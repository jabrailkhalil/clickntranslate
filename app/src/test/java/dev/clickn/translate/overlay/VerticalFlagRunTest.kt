package dev.clickn.translate.overlay

import org.junit.Assert.assertEquals
import org.junit.Test

class VerticalFlagRunTest {
    @Test(timeout = 5000) fun longFlagRunsRetainPairsAndResetAfterOrdinaryCharacters() {
        val first = String(Character.toChars(0x1f1e6))
        val second = String(Character.toChars(0x1f1ef))
        val value = (first + second).repeat(12500) + first + "月" + second.repeat(3)
        val glyphs = VerticalGlyphs(value)
        assertEquals(12504, glyphs.size)
        fun glyph(index: Int) = value.substring(glyphs.start(index), glyphs.end(index))
        assertEquals(first + second, glyph(12499))
        assertEquals(first, glyph(12500))
        assertEquals("月", glyph(12501))
        assertEquals(second + second, glyph(12502))
        assertEquals(second, glyph(12503))
    }
}
