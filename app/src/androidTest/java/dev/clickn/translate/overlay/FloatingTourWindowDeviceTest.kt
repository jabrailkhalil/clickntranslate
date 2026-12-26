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
        // Android 11 limits unused window contexts per process. Only the locale and
        // theme change between cases, so keep one display and overlay window host.
        val winType = WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
        val app = probe.targetContext
        val display = app.getSystemService(DisplayManager::class.java)!!.getDisplay(Display.DEFAULT_DISPLAY)
        val screenContext = app.createDisplayContext(display)
        val base = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) screenContext.createWindowContext(winType, null)
            else screenContext
        val platform = base.getSystemService(WindowManager::class.java)!!
        val locales = listOf("en", "ar", "ru", "de", "fr", "es", "zh-CN")
        for (tag in locales) for (dark in listOf(false, true)) {
            val config = Configuration(base.resources.configuration).apply {
                setLocale(Locale.forLanguageTag(tag))
                if (InstrumentationRegistry.getArguments().getString("largeTourText") == "true") fontScale = 1.3f
                uiMode = (uiMode and Configuration.UI_MODE_NIGHT_MASK.inv()) or
                    if (dark) Configuration.UI_MODE_NIGHT_YES else Configuration.UI_MODE_NIGHT_NO
            }
            val context = base.createConfigurationContext(config)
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
            val focus = Rect()
            fun inspect(stage: String, expectedButtons: Int = 2) {
                probe.waitForIdleSync()
                val export = InstrumentationRegistry.getArguments().getString("floatingRaster") == "true"
                probe.runOnMainSync {
                    val window = checkNotNull(card)
                    assertTrue(window.isAttachedToWindow)
                    assertTrue(window.width > 0 && window.height > 0)
                    assertEquals(Gravity.BOTTOM, checkNotNull(params).gravity and Gravity.VERTICAL_GRAVITY_MASK)
                    val labels = children(window).filterIsInstance<TextView>()
                    for (child in labels) assertTrue(child.text.isNotBlank())
                    val buttons = labels.filterIsInstance<Button>()
                    assertEquals("$tag/$dark/$stage", expectedButtons, buttons.size)
                    val frame = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) platform.floatingFrame()
                        else Rect().also { @Suppress("DEPRECATION") display.getRectSize(it) }
                    val reason = "$tag/$dark/$stage, window=" + window.width + "x" + window.height + " frame=" + frame
                    assertTrue(reason, window.height <= frame.height() && window.width <= frame.width())
                    if (stage == "hold") {
                        val x = checkNotNull(params).x
                        val bottom = frame.height() - checkNotNull(params).y
                        val panel = Rect(x, bottom - window.height, x + window.width, bottom)
                        assertFalse(reason, Rect.intersects(panel, focus))
                        val title = labels.single { it.text == context.getString(R.string.floating_tour_main_title) }
                        val visible = Rect()
                        assertTrue(reason, title.getLocalVisibleRect(visible))
                        assertEquals(reason, title.height, visible.height())
                    }
                    val screen = android.graphics.Point()
                    @Suppress("DEPRECATION")
                    display.getRealSize(screen)
                    for (button in buttons) {
                        val detail = "$tag/$dark/$stage: " + button.text
                        val position = IntArray(2)
                        button.getLocationOnScreen(position)
                        assertTrue(detail, position[0] >= 0 && position[0] + button.width <= screen.x)
                        assertTrue(detail, position[1] >= 0 && position[1] + button.height <= screen.y)
                        assertTrue(detail, button.width > button.paddingLeft + button.paddingRight)
                        val layout = checkNotNull(button.layout)
                        assertTrue(detail, layout.lineCount in 1..2)
                        assertEquals(detail, button.text.length, layout.getLineEnd(layout.lineCount - 1))
                        for (line in 0 until layout.lineCount) assertEquals(detail, 0, layout.getEllipsisCount(line))
                        assertTrue(detail, layout.height <= button.height - button.compoundPaddingTop - button.compoundPaddingBottom)
                        val visible = Rect()
                        assertTrue(detail, button.getLocalVisibleRect(visible))
                        assertEquals(detail, button.width, visible.width())
                        assertEquals(detail, button.height, visible.height())
                    }
                    if (export) {
                        val dir = File(app.cacheDir, "floating-container-qa")
                        check(dir.isDirectory || dir.mkdirs())
                        val image = Bitmap.createBitmap(window.width, window.height, Bitmap.Config.ARGB_8888)
                        try {
                            window.draw(Canvas(image))
                            File(dir, "guide-$tag-$dark-$stage.png").outputStream().use {
                                assertTrue(image.compress(Bitmap.CompressFormat.PNG, 100, it))
                            }
                        } finally { image.recycle() }
                    }
                }
            }
            try {
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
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
                val next = context.getString(R.string.floating_tour_try_next_page)
                probe.runOnMainSync { guide.show(0, context.getString(R.string.floating_tour_progress, 1, 3),
                    context.getString(R.string.menu_next_page), context.getString(R.string.floating_tour_next_page_body),
                    next, { advance++ }, { skip++ }) }
                inspect("step")
                click(next)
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
