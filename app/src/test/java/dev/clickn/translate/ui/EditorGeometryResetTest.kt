package dev.clickn.translate.ui

import dev.clickn.translate.data.Settings
import org.junit.Assert.assertEquals
import org.junit.Test

class EditorGeometryResetTest {
    @Test fun resetTwiceUsesInstallDefaultsAndRetainsEveryUnrelatedField() {
        val initial = Settings()
        val recent = initial.copy(model = "recent", floatingWindowLocked = true, floatingWindowAutoHideWhenObstructing = true)
        val moved = recent.copy(floatingWindowX = 750, floatingWindowY = -300,
            floatingWindowWidthDp = 420, floatingWindowHeightDp = 290)
        assertEquals(recent, moved.resetWindowPlacement())
        assertEquals(recent, moved.resetWindowPlacement().resetWindowPlacement())
    }
}
