package dev.clickn.translate.gallery

import org.junit.Assert.*
import org.junit.Test

class GalleryRasterBoundsTest {
    @Test fun exactPixelBoundariesHaveNoExtraLineAndExtremeValuesStayInsideTheImage() {
        assertEquals(GalleryRect(1, 1, 2, 2), scaledGalleryRect(GalleryRect(49, 49, 98, 98), 147, 147, 3, 3))
        val last = Int.MAX_VALUE
        assertEquals(GalleryRect(0, 0, last, last), scaledGalleryRect(GalleryRect(Int.MIN_VALUE, -1, last, last), 3, 2, last, last))
        assertEquals(GalleryRect(last - 22, last - 22, last, last),
            expandedGalleryEraseRect(GalleryRect(last - 20, last - 20, last, last), last, last))
        assertEquals(Int.MAX_VALUE, largestFittingTextSize(1, Int.MAX_VALUE) { true })
        assertEquals(1, largestFittingTextSize(1, 0) { false })
    }
}
