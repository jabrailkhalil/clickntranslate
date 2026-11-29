package dev.clickn.translate.overlay

import android.content.Context
import android.content.ContextWrapper
import android.hardware.display.DisplayManager
import android.os.Build
import android.os.SystemClock
import android.view.Display
import android.view.MotionEvent
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.view.inspector.WindowInspector
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import dev.clickn.translate.R
import dev.clickn.translate.capture.CaptureRegion
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.SettingsRepository
import dev.clickn.translate.data.SettingsSecretCipher
import androidx.datastore.preferences.core.PreferenceDataStoreFactory
import java.io.File
import java.lang.reflect.InvocationTargetException
import java.lang.reflect.Proxy
import java.util.UUID
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancelAndJoin
import kotlinx.coroutines.job
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Assume.assumeTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class OverlayAttachmentRecoveryDeviceTest {
    private val instrumentation = InstrumentationRegistry.getInstrumentation()

    private fun windowContext(): Context {
        val app = instrumentation.targetContext
        val display = checkNotNull(app.getSystemService(DisplayManager::class.java)?.getDisplay(Display.DEFAULT_DISPLAY))
        val screen = app.createDisplayContext(display)
        return if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R)
            screen.createWindowContext(WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY, null) else screen
    }

    private class WindowFixture(base: Context) : ContextWrapper(base) {
        var reject = true
        var rejectFirstOnly = false
        var attempts = 0
        val attached = mutableListOf<View>()
        private val platform = base.getSystemService(WindowManager::class.java)!!
        private val windows = Proxy.newProxyInstance(javaClass.classLoader, arrayOf(WindowManager::class.java)) { _, method, args ->
            val values = args ?: emptyArray()
            when (method.name) {
                "addView" -> {
                    attempts++
                    if (reject && (!rejectFirstOnly || attempts == 1)) throw WindowManager.BadTokenException()
                    attached.add(values[0] as View)
                    null
                }
                "removeView", "removeViewImmediate" -> { attached.remove(values[0]); null }
                "updateViewLayout" -> null
                else -> try { method.invoke(platform, *values) } catch (wrapped: InvocationTargetException) {
                    throw wrapped.targetException
                }
            }
        } as WindowManager

        override fun getSystemService(name: String): Any? = when (name) {
            Context.DISPLAY_SERVICE -> null // The display disappeared. Window metrics on the original context remain available.
            Context.WINDOW_SERVICE -> windows
            else -> super.getSystemService(name)
        }
    }

    private fun withRepository(block: (Context, SettingsRepository, CoroutineScope) -> Unit) {
        val context = windowContext()
        val file = File(context.cacheDir, "qa-overlay-" + UUID.randomUUID() + ".preferences_pb")
        val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
        val cipher = object : SettingsSecretCipher {
            override fun encrypt(plainText: String): String = error("No credentials in fixture")
            override fun decrypt(cipherText: String): String = error("No credentials in fixture")
        }
        val prefs = PreferenceDataStoreFactory.create(scope = scope) { file }
        try { block(context, SettingsRepository(context, cipher, prefs), scope) }
        finally {
            runBlocking { scope.coroutineContext.job.cancelAndJoin() }
            file.delete()
        }
    }

    @Test fun deniedLanguageAndPresetPanelsRemainClosedAndCanRetry() = instrumentation.runOnMainSync {
        val fixture = WindowFixture(windowContext())
        val language = LanguageQuickSwitchOverlay(fixture)
        val preset = PresetQuickSwitchOverlay(fixture)
        val settings = Settings()
        language.show(settings) { _, _ -> }
        preset.show(settings) { }
        assertEquals(2, fixture.attempts)
        assertFalse(language.isShown())
        assertFalse(preset.isShown())
        fixture.reject = false
        language.show(settings) { _, _ -> }
        preset.show(settings) { }
        assertTrue(language.isShown())
        assertTrue(preset.isShown())
        assertEquals(2, fixture.attached.size)
        language.dismiss()
        preset.dismiss()
        assertTrue(fixture.attached.isEmpty())
    }

    @Test fun missingRegionBorderNeverLeavesInvisibleTouchTargets() = instrumentation.runOnMainSync {
        val fixture = WindowFixture(windowContext()).apply { rejectFirstOnly = true }
        val border = CaptureRegionBorderOverlay(fixture)
        val settings = Settings().copy(captureRegion = CaptureRegion(35, 40, 280, 285),
            captureRegionBorderEnabled = true, captureRegionAdjustmentEnabled = true)
        border.applySettings(settings)
        assertEquals(1, fixture.attempts)
        assertTrue(fixture.attached.isEmpty())
        fixture.reject = false
        border.applySettings(settings)
        assertEquals(6, fixture.attached.size)
        border.hide()
        assertTrue(fixture.attached.isEmpty())
    }

    @Test fun cancelledCountdownCannotStartACaptureAfterTheWindowDisappears() = withRepository { context, repo, scope ->
        val stale = AtomicInteger()
        val complete = CountDownLatch(1)
        instrumentation.runOnMainSync {
            val fixture = WindowFixture(context)
            val manager = OverlayManager(fixture, repo, scope)
            fixture.reject = false
            manager.showStartCountdown(0, "First") { stale.incrementAndGet() }
            manager.cancelStartCountdown()
            fixture.reject = true
            manager.showStartCountdown(0, "Second") { complete.countDown() }
            assertTrue(fixture.attached.isEmpty())
        }
        assertTrue(complete.await(5, TimeUnit.SECONDS))
        assertEquals(0, stale.get())
    }

    @Test fun cancelledMoveAndResizeRestoreTheFloatingWindow() = withRepository { context, repo, scope ->
        val floating = DraggableOverlayWindow(context, repo, scope)
        lateinit var content: View
        try {
            instrumentation.runOnMainSync {
                floating.apply {
                    initialX = 45
                    initialY = 145
                    widthDp = 180
                    heightDp = 140
                }
                content = TextView(context).apply { text = "Gesture target" }
                floating.show(content)
                assertTrue(floating.isShown())
            }
            instrumentation.waitForIdleSync()
            instrumentation.runOnMainSync {
                val bounds = checkNotNull(floating.currentBounds())
                val wrap = generateSequence(content.parent) { it.parent }.filterIsInstance<ScrollView>().first().parent as LinearLayout
                fun send(view: View, action: Int, value: Float) {
                    val now = SystemClock.uptimeMillis()
                    val event = MotionEvent.obtain(now, now, action, value, value, 0)
                    try { assertTrue(view.dispatchTouchEvent(event)) } finally { event.recycle() }
                }
                listOf(wrap.getChildAt(0) to -24f, wrap.getChildAt(wrap.childCount - 1) to 24f).forEach { (handle, delta) ->
                    send(handle, MotionEvent.ACTION_DOWN, 1f)
                    send(handle, MotionEvent.ACTION_MOVE, 1f + delta)
                    assertNotEquals(bounds, floating.currentBounds())
                    send(handle, MotionEvent.ACTION_CANCEL, 1f + delta)
                    assertEquals(bounds, floating.currentBounds())
                }
            }
        } finally { instrumentation.runOnMainSync { floating.hide() } }
    }

    @Test fun emptyTranslationCannotReplaceClipboardFromTheCopyPanel() {
        assumeTrue(Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q)
        val context = windowContext()
        val panel = TranslationBlockCopyOverlay(context)
        try {
            instrumentation.runOnMainSync { panel.show("Keep this", "", Settings()) }
            instrumentation.waitForIdleSync()
            instrumentation.runOnMainSync {
                assertTrue(panel.isShown())
                fun visit(root: View): List<TextView> = when (root) {
                    is TextView -> listOf(root)
                    is ViewGroup -> (0 until root.childCount).flatMap { visit(root.getChildAt(it)) }
                    else -> emptyList()
                }
                val labels = WindowInspector.getGlobalWindowViews().flatMap { visit(it) }
                fun button(id: Int) = labels.last { it.text.toString() == context.getString(id) }
                assertTrue(button(R.string.word_card_btn_copy_source).isEnabled)
                assertFalse(button(R.string.word_card_btn_copy_translation).isEnabled)
            }
        } finally { instrumentation.runOnMainSync { panel.dismiss() } }
    }
}
