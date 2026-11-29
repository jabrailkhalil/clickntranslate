package dev.clickn.translate.overlay

import android.view.WindowManager.LayoutParams
import org.junit.Assert.assertEquals
import org.junit.Test

class OverlayCutoutPolicyTest {
    @Test fun releasesWithNoCutoutApiRetainTheirDefault() {
        for (sdk in 26..27) assertEquals(LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_DEFAULT, overlayDisplayCutoutMode(sdk))
    }

    @Test fun pieAndAndroidTenExtendOnlyIntoShortEdges() {
        for (sdk in 28..29) assertEquals(LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES, overlayDisplayCutoutMode(sdk))
    }

    @Test fun newerSystemsSupportEveryEdge() {
        for (sdk in 30..36) assertEquals(LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_ALWAYS, overlayDisplayCutoutMode(sdk))
    }
}
