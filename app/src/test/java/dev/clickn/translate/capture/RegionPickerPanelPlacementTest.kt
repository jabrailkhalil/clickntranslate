package dev.clickn.translate.capture

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class RegionPickerPanelPlacementTest {
    private fun place(selection: RegionSizeLabelRect?, rtl: Boolean = false) =
        pickerToolbarPosition(600, 800, 240, 70, selection, 12, 16, 32, rtl)

    @Test fun usesPhysicalSelectionCoordinatesInBothReadingDirections() {
        for (rtl in listOf(true, false)) {
            assertEquals(PickerToolbarPosition(140, 282), place(RegionSizeLabelRect(200, 40, 320, 270), rtl))
            assertEquals(PickerToolbarPosition(140, 608), place(RegionSizeLabelRect(200, 690, 320, 780), rtl))
            assertEquals(PickerToolbarPosition(180, 714), place(RegionSizeLabelRect(0, 0, 600, 800), rtl))
        }
        assertEquals(PickerToolbarPosition(344, 698), place(null))
        assertEquals(PickerToolbarPosition(16, 698), place(null, rtl = true))
    }

    @Test fun shortOrNarrowWindowsKeepReachableControlsWithinTheirPhysicalViewport() {
        val selection = RegionSizeLabelRect(-12, 15, 145, 195)
        for (w in 1..100) for (h in 1..100) {
            val bw = minOf(w, 95)
            val bh = minOf(h, 30)
            val (x, y) = pickerToolbarPosition(w, h, bw, bh, selection, 12, 16, 32, false)
            assertTrue(x >= 0 && x + bw <= w && y >= 0 && y + bh <= h)
        }
    }
}
