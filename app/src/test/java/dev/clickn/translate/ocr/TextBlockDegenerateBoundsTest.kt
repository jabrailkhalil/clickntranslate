package dev.clickn.translate.ocr

import dev.clickn.translate.ocr.BubbleClusterer.IntRect
import org.junit.Assert.assertEquals
import org.junit.Test

class TextBlockDegenerateBoundsTest {
    @Test fun aDegenerateLineStillUsesItsContainingBlocksActualAspectRatio() {
        val badWidth = IntRect(45,52,43,53)
        val badHeight = IntRect(100,100,101,98)
        val zero = IntRect(0,0,0,0)
        assertEquals(TextOrientation.VERTICAL_RTL, inferSourceLayoutOrientation(listOf(badWidth), badWidth, TextOrientation.HORIZONTAL_LTR))
        assertEquals(TextOrientation.HORIZONTAL_LTR, inferSourceLayoutOrientation(listOf(badHeight), badHeight, TextOrientation.VERTICAL_RTL))
        assertEquals(TextOrientation.HORIZONTAL_LTR, inferSourceLayoutOrientation(emptyList(), zero, TextOrientation.VERTICAL_RTL))
        assertEquals(TextOrientation.HORIZONTAL_LTR, inferSourceLayoutOrientation(emptyList(), IntRect(Int.MIN_VALUE,0,Int.MAX_VALUE,1)))
    }
}
