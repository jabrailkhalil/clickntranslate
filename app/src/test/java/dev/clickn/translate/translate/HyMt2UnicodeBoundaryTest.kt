package dev.clickn.translate.translate

import org.junit.Assert.assertEquals
import org.junit.Test

class HyMt2UnicodeBoundaryTest {
    @Test
    fun unicodeParagraphAndLineBreaksGetTheSameAllowanceAsCrLf() {
        assertEquals(6, HyMt2GenerationBoundaryPolicy.maxOutputLines("a\r\nb\u0085c\u2028d\u2029e", true))
        assertEquals(0, HyMt2GenerationBoundaryPolicy.maxOutputLines("a\u2028b", false))
    }
}
