package dev.clickn.translate.overlay

import android.content.Context
import android.content.ContextWrapper
import android.graphics.Rect
import android.hardware.display.DisplayManager
import android.os.Build
import android.os.SystemClock
import android.view.Display
import android.view.MotionEvent
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.view.inspector.WindowInspector
import android.widget.Button
import android.widget.ImageView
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

    private companion object {
        // Android 11 caps the number of window contexts without attached views.
        // Share only the real display host. Each case still owns its proxy and windows.
        val overlayContext: Context by lazy {
            val app = InstrumentationRegistry.getInstrumentation().targetContext
            val display = checkNotNull(app.getSystemService(DisplayManager::class.java)?.getDisplay(Display.DEFAULT_DISPLAY))
            val screen = app.createDisplayContext(display)
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R)
                screen.createWindowContext(WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY, null) else screen
        }
    }

    private fun windowContext(): Context = overlayContext

    private class WindowFixture(base: Context) : ContextWrapper(base) {
        var reject = true
        var rejectFirstOnly = false
        var attempts = 0
        val attached = mutableListOf<View>()
        val placements = mutableMapOf<View, WindowManager.LayoutParams>()
        var relayouts = 0
        private val platform = base.getSystemService(WindowManager::class.java)!!
        private val windows = Proxy.newProxyInstance(javaClass.classLoader, arrayOf(WindowManager::class.java)) { _, method, args ->
            val values = args ?: emptyArray()
            when (method.name) {
                "addView" -> {
                    attempts++
                    if (reject && (!rejectFirstOnly || attempts == 1)) throw WindowManager.BadTokenException()
                    attached.add(values[0] as View)
                    placements[values[0] as View] = values[1] as WindowManager.LayoutParams
                    null
                }
                "removeView", "removeViewImmediate" -> { attached.remove(values[0]); null }
                "updateViewLayout" -> {
                    relayouts++
                    placements[values[0] as View] = values[1] as WindowManager.LayoutParams
                    null
                }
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

    private fun exerciseArc(size: Int, count: Int, right: Boolean, bottom: Boolean) = withRepository { context, repo, scope ->
        assumeTrue(Build.VERSION.SDK_INT >= Build.VERSION_CODES.R && android.provider.Settings.canDrawOverlays(context))
        val manager = FloatingButtonManager(context, {}, {}, {}, repo, scope).apply {
            sizeDp = size
            arcMenuPageSize = count
            initialX = if (right) 100_000 else 0
            initialY = if (bottom) 100_000 else 0
        }
        try {
            instrumentation.runOnMainSync { manager.show() }
            instrumentation.waitForIdleSync()
            SystemClock.sleep(950)
            instrumentation.runOnMainSync {
                val shell = WindowInspector.getGlobalWindowViews().filterIsInstance<LiquidFloatingContainer>().single()
                assertTrue(shell.performLongClick())
            }
            instrumentation.waitForIdleSync()
            SystemClock.sleep(1_100)
            instrumentation.runOnMainSync {
                val rows = WindowInspector.getGlobalWindowViews().filterIsInstance<ViewGroup>().flatMap { host ->
                    (0 until host.childCount).map(host::getChildAt).filterIsInstance<android.widget.ImageView>()
                        .filter { it.isClickable && !it.contentDescription.isNullOrBlank() }
                }
                assertEquals(count, rows.size)
                val windows = context.getSystemService(WindowManager::class.java)!!.currentWindowMetrics
                val safe = windows.windowInsets.getInsetsIgnoringVisibility(android.view.WindowInsets.Type.systemBars())
                val frame = android.graphics.Rect(windows.bounds).apply {
                    left += safe.left
                    top += safe.top
                    this.right -= safe.right
                    this.bottom -= safe.bottom
                }
                val bounds = rows.map { button ->
                    val at = IntArray(2).also(button::getLocationOnScreen)
                    val bounds = android.graphics.Rect(at[0], at[1], at[0] + button.width, at[1] + button.height)
                    assertTrue("Action '${button.contentDescription}' at $bounds clipped by $frame", frame.contains(bounds))
                    val visible = android.graphics.Rect()
                    assertTrue(button.getGlobalVisibleRect(visible))
                    assertEquals(button.width, visible.width())
                    assertEquals(button.height, visible.height())
                    bounds
                }
                for ((i, a) in bounds.withIndex()) for (b in bounds.drop(i + 1)) {
                    val gap = kotlin.math.hypot(a.exactCenterX() - b.exactCenterX(), a.exactCenterY() - b.exactCenterY())
                    assertTrue("Overlapping circular controls $a and $b at ${size}dp", gap >= (a.width() + b.width()) / 2f)
                }
                val shell = WindowInspector.getGlobalWindowViews().filterIsInstance<LiquidFloatingContainer>().single()
                val pos = IntArray(2).also(shell::getLocationOnScreen)
                assertEquals(android.graphics.Rect(pos[0], pos[1], pos[0] + shell.width, pos[1] + shell.height),
                    manager.captureExclusionRect())
            }
        } finally {
            instrumentation.runOnMainSync { manager.hide() }
        }
    }

    @Test fun radialMenuStaysVisibleAtBottomRight() = exerciseArc(40, 5, right = true, bottom = true)
    @Test fun smallButtonKeepsMenuActionsSeparate() = exerciseArc(32, 6, right = false, bottom = false)
    @Test fun bigButtonKeepsMenuActionsSeparate() = exerciseArc(96, 6, right = true, bottom = false)

    @Test fun firstUseGuideDoesNotCoverTheButtonOrHighlightedMenuItem() = withRepository { context, repo, scope ->
        assumeTrue(Build.VERSION.SDK_INT >= Build.VERSION_CODES.R && android.provider.Settings.canDrawOverlays(context))
        val frame = context.getSystemService(WindowManager::class.java)!!.floatingFrame()
        val manager = FloatingButtonManager(context, {}, {}, {}, repo, scope).apply {
            initialX = 0
            initialY = frame.height() / 2
            firstUseTourPending = true
        }
        fun bounds(view: View): Rect {
            val location = IntArray(2).also(view::getLocationOnScreen)
            return Rect(location[0], location[1], location[0] + view.width, location[1] + view.height)
        }
        fun descendants(view: View): Sequence<View> = sequence {
            yield(view)
            if (view is ViewGroup) for (index in 0 until view.childCount) yieldAll(descendants(view.getChildAt(index)))
        }
        try {
            instrumentation.runOnMainSync { manager.show() }
            for (step in 0..1) {
                instrumentation.waitForIdleSync()
                SystemClock.sleep(1_100)
                instrumentation.runOnMainSync {
                    val roots = WindowInspector.getGlobalWindowViews().filter { it.isAttachedToWindow }
                    val guide = roots.filterIsInstance<LinearLayout>().single { descendants(it).any { v -> v is Button } }
                    val title = descendants(guide).filterIsInstance<TextView>().first { it.typeface?.isBold == true }
                    val visible = Rect()
                    assertTrue("Hidden title ${title.text}", title.getLocalVisibleRect(visible))
                    assertEquals(title.text.toString(), title.height, visible.height())
                    val shell = roots.filterIsInstance<LiquidFloatingContainer>().single()
                    val target = if (step == 0) shell else roots.filterIsInstance<ViewGroup>().flatMap { host ->
                        (0 until host.childCount).map(host::getChildAt).filterIsInstance<ImageView>()
                    }.single { it.isClickable && it.alpha > .9f && !it.contentDescription.isNullOrBlank() }
                    assertFalse("Covered target ${bounds(target)} guide ${bounds(guide)}",
                        Rect.intersects(bounds(guide), bounds(target)))
                    if (step == 0) assertTrue(shell.performLongClick())
                }
            }
        } finally {
            instrumentation.runOnMainSync { manager.hide() }
        }
    }

    @Test fun replacingANoticeInvalidatesTheOldClickAndFullWidthCoordinatesStayPhysicalInRtl() = withRepository { context, repo, scope ->
        instrumentation.runOnMainSync {
            val config = android.content.res.Configuration(context.resources.configuration).apply {
                setLayoutDirection(java.util.Locale.forLanguageTag("ar"))
            }
            val windows = WindowFixture(context.createConfigurationContext(config)).apply { reject = false }
            val overlay = OverlayManager(windows, repo, scope)
            overlay.showInfoHint("first", 60_000)
            val old = windows.attached.single()
            overlay.showErrorHint("second", 60_000)
            val current = windows.attached.single()
            old.performClick()
            assertSame(current, windows.attached.single())
            current.performClick()
            assertTrue(windows.attached.isEmpty())
            overlay.setPerformanceOverlayEnabled(true)
            val hud = windows.attached.single()
            assertEquals(android.view.Gravity.LEFT, windows.placements.getValue(hud).gravity and android.view.Gravity.HORIZONTAL_GRAVITY_MASK)
            assertTrue((hud as TextView).text.lines().size >= 7)
            overlay.setPerformanceOverlayEnabled(false)
            assertTrue(windows.attached.isEmpty())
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

    @Test fun languageRowsShrinkAfterSearchAndSourceClickAdvancesToTarget() = instrumentation.runOnMainSync {
        val fixture = WindowFixture(windowContext()).apply { reject = false }
        val chooser = LanguageQuickSwitchOverlay(fixture)
        val changes = mutableListOf<Pair<String, String>>()
        chooser.show(Settings(sourceLang = "ru", targetLang = "en")) { s, t -> changes.add(s to t) }
        try {
            val root = fixture.attached.single()
            fun descendants(v: View): Sequence<View> = sequence {
                yield(v)
                if (v is ViewGroup) for (i in 0 until v.childCount) yieldAll(descendants(v.getChildAt(i)))
            }
            fun layout() {
                root.measure(View.MeasureSpec.makeMeasureSpec(720, View.MeasureSpec.EXACTLY),
                    View.MeasureSpec.makeMeasureSpec(1280, View.MeasureSpec.EXACTLY))
                root.layout(0, 0, 720, 1280)
            }
            layout()
            val list = descendants(root).filterIsInstance<android.widget.ListView>().single()
            val input = descendants(root).filterIsInstance<android.widget.EditText>().single()
            val arrow = descendants(root).filterIsInstance<TextView>().single { it.text in setOf("→", "←") }
            val slots = arrow.parent as LinearLayout
            val source = slots.getChildAt(0)
            val target = slots.getChildAt(2)
            for (direction in listOf(View.LAYOUT_DIRECTION_RTL, View.LAYOUT_DIRECTION_LTR)) {
                root.layoutDirection = direction
                layout()
                assertTrue(source.isSelected && !target.isSelected)
                assertEquals(direction == View.LAYOUT_DIRECTION_RTL, source.left > target.left)
                assertEquals("The arrow must point from source to target",
                    if (source.left > target.left) "←" else "→", arrow.text.toString())
            }
            val initialHeight = list.height
            val available = list.adapter.count
            val ja = (0 until available).first { (list.adapter.getItem(it) as? dev.clickn.translate.data.Language)?.code == "ja" }
            assertTrue(list.performItemClick(list.adapter.getView(ja, null, list), ja, list.adapter.getItemId(ja)))
            assertEquals(listOf("ja" to "en"), changes)
            assertFalse((0 until list.adapter.count).any { (list.adapter.getItem(it) as? dev.clickn.translate.data.Language)?.code == dev.clickn.translate.data.Languages.AUTO.code })
            input.setText("qqqx_not_a_language_778")
            layout()
            assertEquals(1, list.adapter.count)
            assertFalse(list.adapter.isEnabled(0))
            assertTrue("filtered list shorter than initial", list.height < initialHeight)
            val bitmap = android.graphics.Bitmap.createBitmap(720, 1280, android.graphics.Bitmap.Config.ARGB_8888)
            try {
                root.draw(android.graphics.Canvas(bitmap))
                File(fixture.filesDir, "qa-overlay-picker-filter.png").outputStream().use {
                    assertTrue(bitmap.compress(android.graphics.Bitmap.CompressFormat.PNG, 100, it))
                }
            } finally { bitmap.recycle() }
        } finally { chooser.dismiss() }
    }

    @Test fun regionMoveFramesAreTouchThroughAndCancelledGesturesDoNotCommit() = instrumentation.runOnMainSync {
        val fixture = WindowFixture(windowContext()).apply { reject = false }
        val moves = mutableListOf<CaptureRegion>()
        val border = CaptureRegionBorderOverlay(fixture) { r, _, _ -> moves.add(r) }
        val original = CaptureRegion(70, 70, 260, 260)
        border.applySettings(Settings().copy(captureRegion = original, captureRegionBorderEnabled = true,
            captureRegionAdjustmentEnabled = true, captureRegionBorderColor = android.graphics.Color.RED))
        try {
            val drawing = fixture.attached.first()
            val outline = requireNotNull(fixture.placements[drawing])
            assertTrue((outline.flags and WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE) != 0)
            assertEquals(android.view.Gravity.LEFT, outline.gravity and android.view.Gravity.HORIZONTAL_GRAVITY_MASK)
            assertTrue(outline.alpha <= .8f)
            val handle = fixture.attached.last()
            assertTrue((requireNotNull(fixture.placements[handle]).flags and WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE) == 0)
            drawing.layout(0, 0, 380, 380)
            val bmp = android.graphics.Bitmap.createBitmap(380, 380, android.graphics.Bitmap.Config.ARGB_8888)
            try {
                drawing.draw(android.graphics.Canvas(bmp))
                assertTrue(android.graphics.Color.alpha(bmp.getPixel(165, 165)) > 0)
                for ((x, y) in listOf(70 to 70, 260 to 70, 70 to 260, 260 to 260)) assertTrue(android.graphics.Color.alpha(bmp.getPixel(x, y)) > 0)
                assertEquals(0, android.graphics.Color.alpha(bmp.getPixel(30, 30)))
                File(fixture.filesDir, "qa-overlay-region-handles.png").outputStream().use {
                    assertTrue(bmp.compress(android.graphics.Bitmap.CompressFormat.PNG, 100, it))
                }
            } finally { bmp.recycle() }
            fun drag(action: Int, x: Int) {
                val event = MotionEvent.obtain(1L, 10L, action, x.toFloat(), 120f, 0)
                try { handle.dispatchTouchEvent(event) } finally { event.recycle() }
            }
            drag(MotionEvent.ACTION_DOWN, 100)
            drag(MotionEvent.ACTION_MOVE, 130)
            assertEquals(0, fixture.relayouts)
            drag(MotionEvent.ACTION_CANCEL, 130)
            assertTrue(moves.isEmpty())
            drag(MotionEvent.ACTION_DOWN, 100)
            drag(MotionEvent.ACTION_UP, 130)
            assertEquals(listOf(CaptureRegion(100, 70, 290, 260)), moves)
        } finally { border.hide() }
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

    @Test fun scaledRepairPatchesFollowCapturePixelsAndCanBeReplacedWhileTheOldFrameIsAlive() = withRepository { context, repo, scope ->
        instrumentation.runOnMainSync {
            val host = WindowFixture(context).apply { reject = false }
            val region = android.graphics.Point(17, 23)
            val manager = OverlayManager(host, repo, scope, regionOffset = region,
                overlayStyleMode = dev.clickn.translate.data.OverlayStyleMode.ADAPTIVE,
                translationBlockInteractionMode = dev.clickn.translate.data.TranslationBlockInteractionMode.OPEN_COPY_PANEL)
            val source = dev.clickn.translate.ocr.TextBlock("Hello", android.graphics.Rect(9, 12, 50, 31))
            manager.showBlocks(listOf(source to "World"))
            val root = host.attached.single() as android.widget.FrameLayout
            val text = root.getChildAt(0)
            val colors = intArrayOf(android.graphics.Color.RED, android.graphics.Color.BLUE,
                android.graphics.Color.RED, android.graphics.Color.BLUE)
            val patch = dev.clickn.translate.ocr.ShapeAwareBubblePatch(0,
                dev.clickn.translate.ocr.BubbleClusterer.IntRect(2, 3, 4, 5), colors, .25f, listOf(0))
            assertEquals(1, manager.showShapeAwareBubblePatches(listOf(patch)))
            assertEquals(View.INVISIBLE, text.visibility)
            val image = (0 until root.childCount).map(root::getChildAt).filterIsInstance<android.widget.ImageView>().single()
            val position = image.layoutParams as android.widget.FrameLayout.LayoutParams
            assertEquals(8+region.x,position.leftMargin)
            assertEquals(12+region.y,position.topMargin)
            assertEquals(8,position.width)
            val frame = (image.drawable as android.graphics.drawable.BitmapDrawable).bitmap
            assertEquals(2,frame.width)
            image.measure(View.MeasureSpec.makeMeasureSpec(8, View.MeasureSpec.EXACTLY), View.MeasureSpec.makeMeasureSpec(8, View.MeasureSpec.EXACTLY))
            image.layout(0,0,8,8)
            val rendered = android.graphics.Bitmap.createBitmap(8,8,android.graphics.Bitmap.Config.ARGB_8888)
            try {
                image.draw(android.graphics.Canvas(rendered))
                assertEquals(android.graphics.Color.RED, rendered.getPixel(0,3))
                assertEquals(android.graphics.Color.BLUE, rendered.getPixel(7,3))
            } finally { rendered.recycle() }
            assertEquals(0,manager.showShapeAwareBubblePatches(emptyList()))
            assertEquals(View.VISIBLE,text.visibility)
            assertFalse("A display list may still reference the previous frame",frame.isRecycled)
            manager.clear()
            assertTrue(host.attached.isEmpty())
        }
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

    private fun tapReadingCard(
        text: String, expected: String?, at: (android.text.Layout) -> Int,
        progress: Float = .8f, dragAway: Boolean = false, disableBeforeUp: Boolean = false,
    ) {
        assumeTrue(Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q)
        val context = windowContext()
        val events = mutableListOf<Pair<String, android.graphics.Rect>>()
        lateinit var panel: TranslationCardOverlay
        androidx.test.core.app.ActivityScenario.launch(dev.clickn.translate.ui.MainActivity::class.java).use {
            instrumentation.runOnMainSync {
                panel = TranslationCardOverlay(context)
                panel.show(text, "translation", null, Settings(), onEnglishWordTapped = { word, area ->
                    events += word to area
                })
            }
            try {
                instrumentation.waitForIdleSync()
                instrumentation.runOnMainSync {
                    fun find(view: View): TextView? {
                        if (view is TextView && view.text.toString() == text) return view
                        if (view is ViewGroup) for (i in 0 until view.childCount) find(view.getChildAt(i))?.let { return it }
                        return null
                    }
                    val source = WindowInspector.getGlobalWindowViews().firstNotNullOf(::find)
                    val layout = requireNotNull(source.layout)
                    val offset = at(layout)
                    val line = layout.getLineForOffset(offset)
                    val left = layout.getPrimaryHorizontal(offset)
                    val right = layout.getPrimaryHorizontal(offset + 1)
                    val x = source.totalPaddingLeft - source.scrollX + left + (right - left) * progress
                    val y = source.totalPaddingTop - source.scrollY + (layout.getLineTop(line) + layout.getLineBottom(line)) / 2f
                    val started = SystemClock.uptimeMillis()
                    fun send(action: Int, time: Long, pointX: Float) {
                        val input = MotionEvent.obtain(started, started + time, action, pointX, y, 0)
                        try { source.dispatchTouchEvent(input) } finally { input.recycle() }
                    }
                    send(MotionEvent.ACTION_DOWN, 0, x)
                    if (dragAway) send(MotionEvent.ACTION_MOVE, 25, x + 120f)
                    if (disableBeforeUp) panel.setSourceWordLookupEnabled(false)
                    send(MotionEvent.ACTION_UP, 55, x)
                    val reason = "text=$text glyph=$offset touch=$x,$y callbacks=$events"
                    assertEquals(reason, listOfNotNull(expected), events.map { it.first })
                    if (expected != null) {
                        val origin = IntArray(2).also(source::getLocationInWindow)
                        assertTrue(reason, events.single().second.contains(origin[0] + x.toInt(), origin[1] + y.toInt()))
                    }
                }
            } finally { instrumentation.runOnMainSync { panel.dismiss() } }
        }
    }

    @Test fun rightHalfOfTheLastLetterOpensTheWord() =
        tapReadingCard("read this", "this", { 8 })

    @Test fun disablingDictionaryLookupDuringATapPreventsOpeningTheWord() =
        tapReadingCard("read this", null, { 8 }, disableBeforeUp = true)

    @Test fun whitespaceNextToTheFirstLetterDoesNotOpenAWord() =
        tapReadingCard("read this", null, { 4 })

    @Test fun dragReturningToItsOriginDoesNotOpenAWord() =
        tapReadingCard("read this", null, { 1 }, .25f, dragAway = true)

    @Test fun wrappedWordPreviewStaysOnTheTappedLine() {
        val longWord = "continuous".repeat(12)
        tapReadingCard(longWord, longWord, { layout ->
            assertTrue("fixture must wrap onto the next line", layout.lineCount >= 2)
            layout.getLineStart(1) + 1
        }, .25f)
    }

    @Test fun englishWordInsideAnRtlParagraphUsesItsOwnBounds() =
        tapReadingCard("ابدأ reading الآن", "reading", { 7 }, .25f)

    @Test fun copyPanelShowsBothSelectableValuesAndCopiesTheChosenSection() {
        assumeTrue(Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q)
        val context = windowContext()
        val panel = TranslationBlockCopyOverlay(context)
        val clipboard = context.getSystemService(android.content.ClipboardManager::class.java)
        val first = "Original " + UUID.randomUUID()
        val second = "Translated " + UUID.randomUUID()
        androidx.test.core.app.ActivityScenario.launch(dev.clickn.translate.ui.MainActivity::class.java).use {
            try {
                instrumentation.runOnMainSync { panel.show(first, second, Settings()) }
                instrumentation.waitForIdleSync()
                instrumentation.runOnMainSync {
                    fun views(view: View): List<TextView> = when (view) {
                        is TextView -> listOf(view)
                        is ViewGroup -> (0 until view.childCount).flatMap { views(view.getChildAt(it)) }
                        else -> emptyList()
                    }
                    val labels = WindowInspector.getGlobalWindowViews().flatMap(::views)
                    val old = clipboard.primaryClip
                    try {
                        for ((value, buttonId) in listOf(first to R.string.word_card_btn_copy_source,
                                second to R.string.word_card_btn_copy_translation)) {
                            val contents = labels.single { it.text.toString() == value }
                            assertTrue("Selectable content", contents.isTextSelectable)
                            val action = labels.single { it.text.toString() == context.getString(buttonId) }
                            assertTrue("Copy action enabled", action.isEnabled)
                            assertTrue(action.performClick())
                            assertEquals(value, clipboard.primaryClip?.getItemAt(0)?.text?.toString())
                            assertEquals(context.getString(R.string.word_card_btn_copied), action.text.toString())
                        }
                    } finally { if (old == null) clipboard.clearPrimaryClip() else clipboard.setPrimaryClip(old) }
                }
            } finally { instrumentation.runOnMainSync { panel.dismiss() } }
        }
    }

    @Test fun readingCardOnlyLooksUpWordsOnShortTapsInsideTheText() {
        assumeTrue(Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q)
        val context = windowContext()
        val card = TranslationCardOverlay(context)
        val words = mutableListOf<String>()
        val source = "Hello readers"
        try {
            instrumentation.runOnMainSync {
                card.show(source, "Translation", null, Settings(dictionaryTapLookupEnabled = true),
                    onEnglishWordTapped = { word, anchor ->
                        assertTrue(anchor.width() > 0 && anchor.height() > 0)
                        words += word
                    })
            }
            instrumentation.waitForIdleSync()
            instrumentation.runOnMainSync {
                assertTrue(card.isShown())
                fun visit(root: View): List<TextView> = when (root) {
                    is TextView -> listOf(root)
                    is ViewGroup -> (0 until root.childCount).flatMap { visit(root.getChildAt(it)) }
                    else -> emptyList()
                }
                val label = WindowInspector.getGlobalWindowViews().flatMap { visit(it) }
                    .single { it.text.toString() == source }
                val layout = requireNotNull(label.layout)
                val x = label.totalPaddingLeft + layout.getPrimaryHorizontal(2)
                val y = label.totalPaddingTop + layout.getLineBottom(0) / 2f
                var time = SystemClock.uptimeMillis()
                fun gesture(at: Float, drag: Boolean = false) {
                    fun send(action: Int, touchX: Float, delay: Long) {
                        val event = MotionEvent.obtain(time, time + delay, action, touchX, at, 0)
                        try { label.dispatchTouchEvent(event) } finally { event.recycle() }
                    }
                    send(MotionEvent.ACTION_DOWN, x, 0)
                    if (drag) send(MotionEvent.ACTION_MOVE, label.width - 1f, 20)
                    send(MotionEvent.ACTION_UP, x, 40)
                    time += 600
                }
                gesture(y, drag = true)
                assertTrue("a drag that returns to the same letter", words.isEmpty())
                assertTrue(label.totalPaddingTop > 0)
                gesture(0f)
                assertTrue("the area above the first line", words.isEmpty())
                gesture(y)
                assertEquals(listOf("Hello"), words)
                card.setSourceWordLookupEnabled(false)
                gesture(y)
                assertEquals(listOf("Hello"), words)
            }
        } finally { instrumentation.runOnMainSync { card.dismiss() } }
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
