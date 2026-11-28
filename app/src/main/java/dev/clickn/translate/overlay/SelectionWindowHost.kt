package dev.clickn.translate.overlay

import android.content.Context
import android.graphics.PixelFormat
import android.hardware.display.DisplayManager
import android.os.Build
import android.view.Display
import android.view.Gravity
import android.view.View
import android.view.WindowManager
import dev.clickn.translate.util.physicalDisplaySize
import timber.log.Timber

/** A focusable selection window captures Back and touches while leaving the keyboard closed. */
internal class SelectionWindowHost(private val context: Context) {
    private val type = WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
    private val manager: WindowManager by lazy {
        val fallback = requireNotNull(context.getSystemService(WindowManager::class.java))
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.S) return@lazy fallback
        val display = context.getSystemService(DisplayManager::class.java)?.getDisplay(Display.DEFAULT_DISPLAY)
            ?: return@lazy fallback
        try {
            context.createWindowContext(display, type, null).getSystemService(WindowManager::class.java) ?: fallback
        } catch (unavailable: RuntimeException) {
            Timber.d(unavailable, "Using the default manager for the capture selector")
            fallback
        }
    }
    private var attached: View? = null
    val isShown: Boolean get() = attached != null

    fun show(view: View, onUnavailable: () -> Unit) {
        if (isShown) return
        val size = physicalDisplaySize(context)
        val flags = WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS or WindowManager.LayoutParams.FLAG_ALT_FOCUSABLE_IM
        val params = WindowManager.LayoutParams(size.width, size.height, type, flags, PixelFormat.TRANSLUCENT)
        params.gravity = Gravity.TOP or Gravity.LEFT
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            params.layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_ALWAYS
            params.fitInsetsTypes = 0
            params.fitInsetsSides = 0
        } else if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
            params.layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES
        }
        try {
            manager.addView(view, params)
            attached = view
            view.requestFocus()
        } catch (unavailable: RuntimeException) {
            Timber.w(unavailable, "Android could not show the capture selector")
            if (attached === view) dismiss()
            onUnavailable()
        }
    }

    fun dismiss() {
        val view = attached ?: return
        attached = null
        try {
            manager.removeView(view)
        } catch (gone: IllegalArgumentException) {
            Timber.d(gone, "The display already dismissed the capture selector")
        }
    }
}
