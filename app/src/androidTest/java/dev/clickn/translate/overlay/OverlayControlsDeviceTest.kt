package dev.clickn.translate.overlay

import android.app.Dialog
import android.content.Context
import android.content.ContextWrapper
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Rect
import android.view.Gravity
import android.view.View
import android.view.WindowManager
import android.widget.FrameLayout
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import dev.clickn.translate.R
import java.lang.reflect.Proxy
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class OverlayControlsDeviceTest {
    private val instrumentation get() = InstrumentationRegistry.getInstrumentation()

    @Test fun failedSecondMarginRemovesTheFirstAndSameWidthCanRetry() = instrumentation.runOnMainSync {
        val app = instrumentation.targetContext
        val installed = mutableListOf<View>()
        val params = mutableListOf<WindowManager.LayoutParams>()
        var rejectSecond = true
        val wm = Proxy.newProxyInstance(javaClass.classLoader, arrayOf(WindowManager::class.java)) { _, op, args ->
            when (op.name) {
                "addView" -> {
                    if (installed.size == 1 && rejectSecond) throw WindowManager.BadTokenException()
                    installed.add(args!![0] as View)
                    params.add(args[1] as WindowManager.LayoutParams)
                }
                "removeView" -> installed.remove(args!![0] as View)
                "updateViewLayout" -> params.add(args!![1] as WindowManager.LayoutParams)
            }
            null
        } as WindowManager
        val scoped = object : ContextWrapper(app) {
            override fun getSystemService(name: String): Any? = if (name == Context.WINDOW_SERVICE) wm else super.getSystemService(name)
        }
        val margins = EdgeInsetPreviewOverlay(scoped)
        margins.update(14)
        assertTrue(installed.isEmpty())
        rejectSecond = false
        margins.update(14)
        assertEquals(2, installed.size)
        margins.update(14)
        assertEquals(3, params.size)
        margins.update(24)
        val latest = params.takeLast(2)
        assertTrue(latest.all { it.width == 24 && it.flags and WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE != 0 })
        assertEquals(listOf(Gravity.LEFT, Gravity.RIGHT), latest.map { it.gravity and Gravity.HORIZONTAL_GRAVITY_MASK })
        margins.update(0)
        assertTrue(installed.isEmpty())
    }

    @Test fun bothRingsAcceptRequestsBeforeAttachAndStopAfterTheWindowIsRemoved() {
        val app = instrumentation.targetContext
        var dialog: Dialog? = null
        lateinit var hold: LongPressGuideView
        lateinit var loop: LoopProgressView
        try {
            instrumentation.runOnMainSync {
                val root = FrameLayout(app)
                hold = LongPressGuideView(app)
                loop = LoopProgressView(app)
                root.addView(hold, 80, 80)
                root.addView(loop, 80, 80)
                hold.beginPress(0)
                loop.startIndeterminate(0)
                val d = Dialog(app, R.style.Theme_ClickTranslate_Transparent)
                d.setContentView(root)
                d.window!!.setType(WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY)
                d.show()
                dialog = d
            }
            instrumentation.waitForIdleSync()
            instrumentation.runOnMainSync {
                val surface = Bitmap.createBitmap(80, 80, Bitmap.Config.ARGB_8888)
                try {
                    val pixels = IntArray(6400)
                    fun painted(view: View): Int {
                        surface.eraseColor(0)
                        view.draw(Canvas(surface))
                        surface.getPixels(pixels, 0, 80, 0, 0, 80, 80)
                        return pixels.count { it ushr 24 != 0 }
                    }
                    assertTrue(painted(hold) > 0)
                    assertTrue(painted(loop) > 0)
                    loop.stop()
                    assertEquals(0, painted(loop))
                    hold.stop()
                    assertEquals(View.GONE, hold.visibility)
                    dialog?.dismiss()
                    dialog = null
                    assertFalse(loop.isAttachedToWindow)
                } finally { surface.recycle() }
            }
        } finally { instrumentation.runOnMainSync { dialog?.dismiss() } }
    }
}
