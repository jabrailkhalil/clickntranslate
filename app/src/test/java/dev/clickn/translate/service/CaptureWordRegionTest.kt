package dev.clickn.translate.service

import android.graphics.Rect
import dev.clickn.translate.capture.CaptureRegion
import dev.clickn.translate.capture.OverlayCaptureRect
import dev.clickn.translate.data.Settings
import kotlinx.coroutines.test.runTest
import org.junit.Assert.*
import org.junit.Test

class CaptureWordRegionTest {
    @Test fun remembersOnlyAtUsersRequestAndRescalesOnlyWhenTheDisplayChanges() = runTest {
        val region = CaptureRegion(4, 8, 200, 40)
        val saved = Settings(wordSelectRememberRegion = true, wordSelectLastRegion = region,
            wordSelectLastRegionSavedScreenW = 1000, wordSelectLastRegionSavedScreenH = 500)
        assertNull(initialWordSelection(saved.copy(wordSelectRememberRegion = false), 500, 1000) { error("unexpected write") })
        assertNull(initialWordSelection(saved.copy(wordSelectLastRegion = null), 500, 1000) { error("unexpected write") })
        assertSame(region, initialWordSelection(saved, 1000, 500) { error("unexpected write") })
        val remapped = CaptureRegion(2, 16, 100, 80)
        var writes = 0
        assertSame(remapped, initialWordSelection(saved, 500, 1000) { writes++; remapped })
        assertEquals(1, writes)
    }

    @Test fun scaledFrameAndClippedScreenSelectionUseTheSameSpaceAsTheFloatingMask() {
        fun rect(l: Int, t: Int, r: Int, b: Int) = Rect().apply { left = l; top = t; right = r; bottom = b }
        assertEquals(OverlayCaptureRect(25, 50, 226, 151),
            wordSelectionPixels(rect(51,100,451,301), 1000, 600, 500, 300))
        assertEquals(OverlayCaptureRect(0,0,500,300),
            wordSelectionPixels(rect(-8,-4,1005,601),1000,600,500,300))
        assertNull(wordSelectionPixels(rect(1001,40,1020,100),1000,600,500,300))
        assertNull(wordSelectionPixels(rect(20,40,36,100),1000,600,500,300))
    }
}
