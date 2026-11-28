package dev.clickn.translate.ocr

import org.junit.Assert.*
import org.junit.Test

class CloudOcrCoordinatesTest {
    @Test fun mapsOutwardAndClipsAtBothScreenEdges() {
        assertEquals(9, ocrProjectedEdge(4, 9, 21, false))
        assertEquals(12, ocrProjectedEdge(5, 9, 21, true))
        assertEquals(0, ocrProjectedEdge(Long.MIN_VALUE, 4096, 5000, false))
        assertEquals(5000, ocrProjectedEdge(Long.MAX_VALUE, 4096, 5000, true))
        assertEquals(Int.MAX_VALUE, ocrProjectedEdge(Int.MAX_VALUE.toLong(), Int.MAX_VALUE, Int.MAX_VALUE, true))
    }

    @Test fun fitsRowsOnOnePixelOrFullHeightCaptures() {
        assertEquals(80 until 140, ocrFallbackBand(0, 2, 200))
        assertEquals(140 until 200, ocrFallbackBand(1, 2, 200))
        assertEquals(0 until 5, ocrFallbackBand(0, 2, 11))
        assertEquals(5 until 11, ocrFallbackBand(1, 2, 11))
        for (i in 0 until 31) assertEquals(0..0, ocrFallbackBand(i, 31, 1))
    }
}
