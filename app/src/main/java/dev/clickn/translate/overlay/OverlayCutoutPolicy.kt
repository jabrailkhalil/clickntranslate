package dev.clickn.translate.overlay

import android.graphics.Rect
import android.os.Build
import android.view.WindowInsets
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

/** The button, its menu and first-run hints all use coordinates relative to the same usable frame. */
internal fun WindowManager.LayoutParams.fitFloatingFrame() {
    allowOverlayInDisplayCutout()
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
        setFitInsetsTypes(WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout())
        setFitInsetsIgnoringVisibility(true)
    }
}

@androidx.annotation.RequiresApi(Build.VERSION_CODES.R)
internal fun WindowManager.floatingFrame(): Rect {
    val metrics = currentWindowMetrics
    val inset = metrics.windowInsets.getInsetsIgnoringVisibility(
        WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout())
    return Rect(0, 0,
        (metrics.bounds.width() - inset.left - inset.right).coerceAtLeast(1),
        (metrics.bounds.height() - inset.top - inset.bottom).coerceAtLeast(1))
}
