package dev.clickn.translate.util

import android.content.Context
import android.hardware.display.DisplayManager
import android.os.Build
import android.util.DisplayMetrics
import android.view.Display
import android.view.WindowManager

internal data class DisplayPixelSize(val width: Int, val height: Int) {
    val isValid get() = width > 0 && height > 0
}

internal fun selectPhysicalDisplaySize(realDisplay: DisplayPixelSize, maximumWindow: DisplayPixelSize, resources: DisplayPixelSize): DisplayPixelSize =
    when {
        realDisplay.isValid -> realDisplay
        maximumWindow.isValid -> maximumWindow
        resources.isValid -> resources
        else -> DisplayPixelSize(1, 1)
    }

@Suppress("DEPRECATION")
internal fun physicalDisplaySize(context: Context): DisplayPixelSize {
    val display = context.getSystemService(DisplayManager::class.java)?.getDisplay(Display.DEFAULT_DISPLAY)
    val real = runCatching {
        val pixels = DisplayMetrics()
        display?.getRealMetrics(pixels)
        DisplayPixelSize(pixels.widthPixels, pixels.heightPixels)
    }.getOrNull()
    if (real != null && real.isValid) return real
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
        val extent = runCatching {
            context.getSystemService(WindowManager::class.java)?.maximumWindowMetrics?.bounds?.let { DisplayPixelSize(it.width(), it.height()) }
        }.getOrNull()
        if (extent != null && extent.isValid) return extent
    }
    val metrics = context.resources.displayMetrics
    return DisplayPixelSize(metrics.widthPixels, metrics.heightPixels).takeIf { it.isValid } ?: DisplayPixelSize(1, 1)
}
