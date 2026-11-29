// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.overlay

import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class DraggableOverlayGeometryTest {

    @Test
    fun constrainOverlayWindowSize_handlesSavedSizesAcrossScreenChanges() {
        data class Case(
            val name: String,
            val requestedWidth: Int,
            val requestedHeight: Int,
            val screenWidth: Int,
            val screenHeight: Int,
            val minimumWidth: Int,
            val minimumHeight: Int,
            val expected: OverlayWindowSize,
        )

        val cases = listOf(
            Case("landscape width on portrait", 1800, 900, 1080, 2400, 480, 300,
                OverlayWindowSize(1080, 900)),
            Case("size already fits", 900, 700, 1080, 2400, 480, 300,
                OverlayWindowSize(900, 700)),
            Case("both dimensions exceed screen", 3000, 3000, 1080, 2400, 480, 300,
                OverlayWindowSize(1080, 2400)),
            Case("requested dimensions below minimum", 100, 80, 1080, 2400, 480, 300,
                OverlayWindowSize(480, 300)),
            Case("screen smaller than minimum", 500, 400, 320, 240, 480, 300,
                OverlayWindowSize(320, 240)),
            Case("resize from the lower right corner", 460, 820, 7, 18, 480, 300,
                OverlayWindowSize(7, 18)),
            Case("invalid requested dimensions", 0, -1, 1080, 2400, 480, 300,
                OverlayWindowSize(480, 300)),
        )

        cases.forEach { case ->
            val actual = constrainOverlayWindowSize(
                requestedWidthPx = case.requestedWidth,
                requestedHeightPx = case.requestedHeight,
                screenWidthPx = case.screenWidth,
                screenHeightPx = case.screenHeight,
                minimumWidthPx = case.minimumWidth,
                minimumHeightPx = case.minimumHeight,
            )
            assertEquals(case.name, case.expected, actual)
        }
    }

    @Test
    fun openingMovingAndResizingRespectTheActualDisplay() {
        val screen = 700 to 1000
        val centered = FloatingFrame.open(-1, -1, 300, 160, screen, 40)
        assertEquals(FloatingFrame(200, 420, 300, 160), centered)
        assertEquals(FloatingFrame(400, 0, 300, 160), centered.dragged(Int.MAX_VALUE, Int.MIN_VALUE, screen))
        assertEquals(FloatingFrame(200, 420, 500, 580), centered.resized(Int.MAX_VALUE, Int.MAX_VALUE, screen, 160, 100))
        assertEquals(FloatingFrame(0, 0, 300, 200), FloatingFrame.open(20, 20, 1000, 1000, 300 to 200, 40))
        assertEquals(FloatingFrame(1, 40, 200, 120), FloatingFrame.open(1, 16, 200, 120, screen, 40))
    }
}
