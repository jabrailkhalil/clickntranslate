package dev.clickn.translate.overlay

import android.content.Context
import android.graphics.PixelFormat
import android.os.Build
import android.view.Gravity
import android.view.View
import android.view.WindowManager
import timber.log.Timber

/** Two touch-through guides leave the area between the margins outside either window. */
internal class EdgeInsetPreviewOverlay(private val context: Context) {
    private val windows get() = context.getSystemService(Context.WINDOW_SERVICE) as? WindowManager
    private val shown = LinkedHashMap<Int, View>(2)
    private var applied = 0

    fun update(userInsetPx: Int) {
        if (userInsetPx <= 0) return hide()
        if (userInsetPx == applied && shown.size == 2) return
        val manager = windows ?: return
        try {
            for (edge in intArrayOf(Gravity.LEFT, Gravity.RIGHT)) {
                val parameters = WindowManager.LayoutParams(
                    userInsetPx, WindowManager.LayoutParams.MATCH_PARENT, WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
                    WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE or
                        WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS, PixelFormat.TRANSLUCENT,
                ).apply {
                    gravity = Gravity.TOP or edge
                    if (Build.VERSION.SDK_INT >= 30) layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_ALWAYS
                    else if (Build.VERSION.SDK_INT >= 28) layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES
                }
                val previous = shown[edge]
                if (previous != null) manager.updateViewLayout(previous, parameters)
                else {
                    val strip = View(context).apply {
                        setBackgroundColor(0x55ff4081)
                        importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
                    }
                    manager.addView(strip, parameters)
                    shown[edge] = strip
                }
            }
            applied = userInsetPx
        } catch (unavailable: RuntimeException) {
            Timber.d(unavailable, "Could not show both screen margins")
            hide()
        }
    }

    fun hide() {
        applied = 0
        val manager = windows
        for (view in shown.values) {
            try { manager?.removeView(view) }
            catch (gone: RuntimeException) { Timber.d(gone, "Screen margin is already detached") }
        }
        shown.clear()
    }
}
