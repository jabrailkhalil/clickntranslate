package dev.clickn.translate.capture

import org.junit.Assert.*
import org.junit.Test

class SelectedCaptureBoundsTest {
    @Test fun anExplicitRegionNeedsAtLeastNineVisiblePixelsInBothDirections() {
        val excluded = listOf(
            CaptureRegion(110, 20, 135, 55), CaptureRegion(-40, 0, -5, 80),
            CaptureRegion(-4, 0, 8, 30), CaptureRegion(0, 92, 15, 105),
            CaptureRegion(16, 5, 8, 45), CaptureRegion(60, 20, 68, 45),
            CaptureRegion(Int.MAX_VALUE, 0, Int.MIN_VALUE + 30, 100)
        )
        for (area in excluded) assertNull(area.toString(), area.intersectFrame(100, 100))
        assertEquals(CaptureRegion(0, 5, 9, 14), CaptureRegion(-7, 5, 9, 14).intersectFrame(100, 100))
        assertEquals(CaptureRegion(91, 91, 100, 100), CaptureRegion(91, 91, 121, 119).intersectFrame(100, 100))
        assertNull(CaptureRegion(1, 1, 30, 30).intersectFrame(0, 100))
    }

    @Test fun clippedSourceStartsAtTheDisplayedOrigin() {
        assertEquals(CaptureRegionOrigin(0, 14), captureRegionOrigin(CaptureRegion(-20, 14, 25, 50)))
        assertEquals(CaptureRegionOrigin(10, 0), captureRegionOrigin(CaptureRegion(10, -2, 30, 16)))
        assertEquals(CaptureRegionOrigin(0, 0), captureRegionOrigin(null))
    }
}
