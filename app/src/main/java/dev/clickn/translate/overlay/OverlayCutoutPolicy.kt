package dev.clickn.translate.overlay

import android.os.Build
import android.view.WindowManager

/** A view using physical screen coordinates must request a cutout mode that its OS supports. */
internal fun overlayDisplayCutoutMode(sdk: Int): Int = when {
    sdk >= Build.VERSION_CODES.R -> WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_ALWAYS
    sdk >= Build.VERSION_CODES.P -> WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES
    else -> WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_DEFAULT
}

internal fun WindowManager.LayoutParams.allowOverlayInDisplayCutout() {
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
        layoutInDisplayCutoutMode = overlayDisplayCutoutMode(Build.VERSION.SDK_INT)
    }
}
