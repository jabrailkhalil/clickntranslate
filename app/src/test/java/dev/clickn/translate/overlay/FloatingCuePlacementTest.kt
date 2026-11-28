package dev.clickn.translate.overlay

import org.junit.Assert.assertEquals
import org.junit.Test

class FloatingCuePlacementTest {
    @Test fun physicalEdgesAndSmallSplitScreenKeepTheEntireHintInView() {
        val left = OverlayIntRect(3, 30, 23, 50)
        val right = OverlayIntRect(90, 70, 110, 94)
        assertEquals(26 to 35, cuePosition(left, true, 110, 94, 40, 14, 3, 8, 5))
        assertEquals(47 to 77, cuePosition(right, false, 110, 94, 40, 14, 3, 8, 5))
        assertEquals(0 to 0, cuePosition(left, true, 22, 26, 22, 26, 13, 18, 10))
        val outside = OverlayIntRect(1, 2, Int.MAX_VALUE, 40)
        assertEquals(70 to 16, cuePosition(outside, true, 110, 94, 40, 14, 19, 8, 5))
    }
}
