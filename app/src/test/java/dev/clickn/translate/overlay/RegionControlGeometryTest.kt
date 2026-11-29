package dev.clickn.translate.overlay
import dev.clickn.translate.capture.CaptureRegion
import org.junit.Assert.*
import org.junit.Test
class RegionControlGeometryTest {
    private val frame = CaptureRegion(100, 80, 220, 200)
    @Test fun everyCornerDragKeepsTheOppositeCornerStationaryAndCenterMovesBoth() {
        val expected = listOf(CaptureRegion(110,95,220,200),CaptureRegion(100,95,230,200),
            CaptureRegion(110,80,220,215),CaptureRegion(100,80,230,215),CaptureRegion(110,95,230,215))
        assertEquals(expected, BorderControl.entries.map { it.adjust(frame,10,15,400,400,40) })
        assertEquals(listOf(100 to 80,220 to 80,100 to 200,220 to 200,160 to 140), BorderControl.entries.map { it.center(frame) })
    }
    @Test fun centerClampsAndCornerCannotInvertThroughOtherHandle() {
        assertEquals(CaptureRegion(0,0,120,120), BorderControl.CENTER.adjust(frame,-400,-400,400,400,40))
        assertEquals(CaptureRegion(180,160,220,200), BorderControl.NW.adjust(frame,999,999,400,400,40))
    }
}
