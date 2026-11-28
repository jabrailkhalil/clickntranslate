package dev.clickn.translate.overlay

import android.content.Context
import android.content.res.Configuration
import android.graphics.Bitmap
import android.graphics.Canvas
import android.hardware.display.DisplayManager
import android.os.Build
import android.view.Display
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.widget.Button
import android.widget.TextView
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import dev.clickn.translate.R
import java.io.File
import java.lang.reflect.InvocationTargetException
import java.lang.reflect.Proxy
import java.util.Locale
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class FloatingTourWindowDeviceTest {
    private val probe = InstrumentationRegistry.getInstrumentation()
    private fun children(view: View): List<View> = buildList {
        add(view)
        if (view is ViewGroup) for (index in 0 until view.childCount) addAll(children(view.getChildAt(index)))
    }

    @Test fun skipConfirmationContinuesOrFinishesInBothThemes() {
        for (dark in listOf(false, true)) {
            val winType = WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
            val app = probe.targetContext
            val display = app.getSystemService(DisplayManager::class.java)!!.getDisplay(Display.DEFAULT_DISPLAY)
            val base = if (Build.VERSION.SDK_INT >= 30) app.createDisplayContext(display).createWindowContext(winType, null)
                else app.createDisplayContext(display)
            val config = Configuration(base.resources.configuration).apply {
                setLocale(if (dark) Locale.forLanguageTag("ar") else Locale.ENGLISH)
                uiMode = (uiMode and Configuration.UI_MODE_NIGHT_MASK.inv()) or
                    if (dark) Configuration.UI_MODE_NIGHT_YES else Configuration.UI_MODE_NIGHT_NO
            }
            val context = base.createConfigurationContext(config)
            val platform = base.getSystemService(WindowManager::class.java)!!
            var card: View? = null
            var params: WindowManager.LayoutParams? = null
            val monitor = Proxy.newProxyInstance(javaClass.classLoader, arrayOf(WindowManager::class.java)) { _, method, args ->
                val values = args ?: emptyArray()
                val result = try { method.invoke(platform, *values) } catch (wrap: InvocationTargetException) { throw wrap.targetException }
                when (method.name) {
                    "addView" -> { card = values[0] as View; params = values[1] as WindowManager.LayoutParams }
                    "removeView" -> if (values[0] === card) card = null
                }
                result
            } as WindowManager
            val guide = FloatingMenuTourOverlay(context, monitor, winType)
            var advance = 0
            var skip = 0
            fun click(text: String) = probe.runOnMainSync {
                val button = children(checkNotNull(card)).filterIsInstance<Button>().single { it.text.toString() == text }
                assertTrue(button.performClick())
            }
            fun inspect(stage: String) {
                probe.waitForIdleSync()
                val export = InstrumentationRegistry.getArguments().getString("floatingRaster") == "true"
                probe.runOnMainSync {
                    val window = checkNotNull(card)
                    assertTrue(window.isAttachedToWindow)
                    assertTrue(window.width > 0 && window.height > 0)
                    assertEquals(Gravity.BOTTOM, checkNotNull(params).gravity and Gravity.VERTICAL_GRAVITY_MASK)
                    for (child in children(window).filterIsInstance<TextView>()) assertTrue(child.text.isNotBlank())
                    if (export) {
                        val dir = File(app.cacheDir, "floating-container-qa")
                        check(dir.isDirectory || dir.mkdirs())
                        val image = Bitmap.createBitmap(window.width, window.height, Bitmap.Config.ARGB_8888)
                        try {
                            window.draw(Canvas(image))
                            File(dir, "guide-" + dark + "-" + stage + ".png").outputStream().use {
                                assertTrue(image.compress(Bitmap.CompressFormat.PNG, 100, it))
                            }
                        } finally { image.recycle() }
                    }
                }
            }
            try {
                probe.runOnMainSync { guide.show(0, "1 / 3", "Select text", "Tap the handle, then select an area.",
                    "Next", { advance++ }, { skip++ }) }
                inspect("step")
                click("Next")
                assertEquals(1, advance)
                click(context.getString(R.string.floating_tour_skip))
                inspect("confirm")
                click(context.getString(R.string.floating_tour_continue))
                inspect("restored")
                assertEquals(0, skip)
                click(context.getString(R.string.floating_tour_skip))
                click(context.getString(R.string.floating_tour_confirm_skip))
                assertEquals(1, skip)
            } finally { probe.runOnMainSync { guide.dismiss() } }
        }
    }
}
