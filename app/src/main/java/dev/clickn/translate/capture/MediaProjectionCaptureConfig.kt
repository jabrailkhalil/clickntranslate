package dev.clickn.translate.capture

import android.hardware.display.DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR

/** Capture the user's selected display or app via the granted MediaProjection. */
internal object MediaProjectionCaptureConfig {
    val virtualDisplayFlags: Int get() = VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR
}
