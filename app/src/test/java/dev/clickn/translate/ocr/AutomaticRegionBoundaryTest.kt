package dev.clickn.translate.ocr

import org.junit.Assert.*
import org.junit.Test

class AutomaticRegionBoundaryTest {
    private fun overlaps(a: MergeDebugRect,b: MergeDebugRect) = automaticRegionsOverlap(a,b,{it.left},{it.top},{it.right},{it.bottom})

    @Test fun overlapsIncludeHalfAndRejectInvalidOrTouchingBounds() {
        val b = MergeDebugRect(0,0,20,10)
        assertTrue(overlaps(b, MergeDebugRect(10,0,30,10)))
        assertFalse(overlaps(b, MergeDebugRect(11,0,31,10)))
        assertFalse(overlaps(b, MergeDebugRect(20,0,40,10)))
        assertFalse(overlaps(b, MergeDebugRect(5,5,2,2)))
        val huge = MergeDebugRect(Int.MIN_VALUE,Int.MIN_VALUE,Int.MAX_VALUE,Int.MAX_VALUE)
        assertTrue(overlaps(huge, b))
        assertTrue(overlaps(huge, huge))
    }
}
