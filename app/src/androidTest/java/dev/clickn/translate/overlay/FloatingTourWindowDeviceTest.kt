package dev.clickn.translate.overlay

import android.content.Context
import android.content.res.Configuration
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Rect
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
        for (dark in listOf(false, true)) exercise(if (dark) "ar" else "en", dark)
    }

    @Test fun pageAndSkipActionsStayReachableInAllInterfaceLanguages() {
        for (language in listOf("ru", "de", "fr", "es", "zh-CN", "en")) {
            exercise(language, dark = language in setOf("ru", "fr", "zh-CN"), localized = true)
        }
    }

    private fun exercise(language: String, dark: Boolean, localized: Boolean = false) {
        val winType = WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
        val app = probe.targetContext
        val display = app.getSystemService(DisplayManager::class.java)!!.getDisplay(Display.DEFAULT_DISPLAY)
        val base = if (Build.VERSION.SDK_INT >= 30) app.createDisplayContext(display).createWindowContext(winType, null)
            else app.createDisplayContext(display)
        val config = Configuration(base.resources.configuration).apply {
            setLocale(Locale.forLanguageTag(language))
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
        val focus = Rect()
        fun click(text: String) = probe.runOnMainSync {
            val button = children(checkNotNull(card)).filterIsInstance<Button>().single { it.text.toString() == text }
            assertTrue(button.performClick())
        }
        fun inspect(stage: String, expectedButtons: Int = 2) {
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
                        val label = if (localized) language else dark.toString()
                        File(dir, "guide-$label-$stage.png").outputStream().use {
                            assertTrue(image.compress(Bitmap.CompressFormat.PNG, 100, it))
                        }
                    } finally { image.recycle() }
                }
                val frame = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) platform.floatingFrame()
                    else Rect().also { @Suppress("DEPRECATION") display.getRectSize(it) }
                val reason = "$language $stage, window=" + window.width + "x" + window.height + " frame=" + frame
                assertTrue(reason, window.height <= frame.height() && window.width <= frame.width())
                val buttons = children(window).filterIsInstance<Button>()
                assertEquals(expectedButtons, buttons.size)
                if (stage == "hold") {
                    val x = checkNotNull(params).x
                    val bottom = frame.height() - checkNotNull(params).y
                    val panel = Rect(x, bottom - window.height, x + window.width, bottom)
                    assertFalse(reason, Rect.intersects(panel, focus))
                    val title = children(window).filterIsInstance<TextView>().single {
                        it.text == context.getString(R.string.floating_tour_main_title)
                    }
                    val visible = Rect()
                    assertTrue(reason, title.getLocalVisibleRect(visible))
                    assertEquals(reason, title.height, visible.height())
                }
                for (button in buttons) {
                    val visible = Rect()
                    val what = "$reason action=" + button.text
                    assertTrue(what, button.getLocalVisibleRect(visible))
                    assertEquals(what, button.width, visible.width())
                    assertEquals(what, button.height, visible.height())
                    assertTrue(what, button.lineCount in 1..2)
                    assertTrue(what, button.layout.height <= button.height - button.compoundPaddingTop - button.compoundPaddingBottom)
                    for (line in 0 until button.lineCount) assertEquals(what, 0, button.layout.getEllipsisCount(line))
                }
            }
        }
        val nextLabel = context.getString(R.string.floating_tour_try_next_page)
        try {
            if (localized && Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                probe.runOnMainSync {
                    val center = platform.floatingFrame().height() / 2 - 1
                    val density = context.resources.displayMetrics.density
                    focus.set(0, center - (density * 30).toInt(), (density * 170).toInt(), center + (density * 30).toInt())
                    guide.show(center,
                        context.getString(R.string.floating_tour_progress, 1, 6),
                        context.getString(R.string.floating_tour_main_title),
                        context.getString(R.string.floating_tour_main_body, context.getString(R.string.menu_full_screen_skill)),
                        null, {}, { skip++ }, focusArea = focus)
                }
                inspect("hold", expectedButtons = 1)
            }
            probe.runOnMainSync {
                if (localized) {
                    guide.show(0, context.getString(R.string.floating_tour_progress, 2, 6), nextLabel,
                        context.getString(R.string.floating_tour_next_page_body), nextLabel, { advance++ }, { skip++ })
                } else {
                    guide.show(0, "1 / 3", "Select text", "Tap the handle, then select an area.",
                        "Next", { advance++ }, { skip++ })
                }
            }
            inspect("step")
            click(if (localized) nextLabel else "Next")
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
