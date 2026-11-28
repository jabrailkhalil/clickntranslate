package dev.clickn.translate.ocr

import org.junit.Assert.assertEquals
import org.junit.Test

class PaddleRecognitionCropBoundsTest {
    @Test
    fun bitmapCropDimensionsUseExclusiveRightAndBottom() {
        val bounds = PaddleRecognitionCropPolicy.Bounds(9, 12, 37, 26)
        assertEquals(28, bounds.width)
        assertEquals(14, bounds.height)
        assertEquals(0, bounds.copy(right = bounds.left).width)
    }
}
