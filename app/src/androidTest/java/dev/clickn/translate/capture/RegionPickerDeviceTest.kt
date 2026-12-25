package dev.clickn.translate.capture

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Rect
import android.os.SystemClock
import android.view.MotionEvent
import android.view.View
import android.view.ViewConfiguration
import android.view.ViewGroup
import android.widget.Button
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import java.io.File
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class RegionPickerDeviceTest {
    private val instrument get() = InstrumentationRegistry.getInstrumentation()
    private val context: Context get() = instrument.targetContext

    private fun event(view: RegionPickerView, action: Int, x: Int, y: Int, time: Long) {
        val event = MotionEvent.obtain(time, time, action, x.toFloat(), y.toFloat(), 0)
        try { assertTrue(view.dispatchTouchEvent(event)) } finally { event.recycle() }
    }

    private fun drag(view: RegionPickerView, x1: Int, y1: Int, x2: Int, y2: Int) {
        val time = SystemClock.uptimeMillis()
        event(view, MotionEvent.ACTION_DOWN, x1, y1, time)
        event(view, MotionEvent.ACTION_MOVE, x2, y2, time + 20)
        event(view, MotionEvent.ACTION_UP, x2, y2, time + 40)
    }

    @Test fun drawingAdjustingAndQuickTranslationUseTheSamePhysicalRectangle() = instrument.runOnMainSync {
        val box = RegionPickerView(context, null, {})
        box.layout(0, 0, 800, 1000)
        drag(box, 650, 720, 150, 180)
        assertEquals(RegionPickerView.Mode.ADJUSTING, box.currentMode())
        assertEquals(Rect(150, 180, 650, 720), box.currentRect())
        val bitmap = Bitmap.createBitmap(800, 1000, Bitmap.Config.ARGB_8888)
        try {
            box.draw(Canvas(bitmap))
            assertEquals(Color.TRANSPARENT, bitmap.getPixel(400, 400))
            assertEquals(153, Color.alpha(bitmap.getPixel(45, 45)))
            assertEquals(Color.WHITE, bitmap.getPixel(150, 180))
            if (InstrumentationRegistry.getArguments().getString("regionSnapshot") == "true") {
                File(context.cacheDir, "qa-region-picker.png").outputStream().use {
                    assertTrue(bitmap.compress(Bitmap.CompressFormat.PNG, 100, it))
                }
            }
        } finally { bitmap.recycle() }
        drag(box, 400, 450, 430, 475)
        assertEquals(Rect(180, 205, 680, 745), box.currentRect())
        box.resetToDrawing()
        assertNull(box.currentRect())
        var submitted: Rect? = null
        val instant = RegionPickerView(context, null, {}, skipAdjustment = true)
        instant.onDrawingComplete = { submitted = it }
        instant.layout(0, 0, 800, 1000)
        drag(instant, 150, 180, 650, 720)
        assertEquals(Rect(150, 180, 650, 720), submitted)
    }

    @Test fun aSmallSplitWindowAndAnOffscreenSavedBoxCanBeAdjustedAndCancelled() = instrument.runOnMainSync {
        var cancelled = 0
        val picker = RegionPickerView(context, Rect(-50, 400, 1700, 1500), { cancelled++ })
        picker.layout(0, 0, 31, 22)
        val rect = requireNotNull(picker.currentRect())
        assertTrue(Rect(0, 0, 31, 22).contains(rect))
        picker.requestCancel()
        assertEquals(1, cancelled)
        val panel = RegionPickerPanel(context, picker, { cancelled++ }, {})
        panel.measure(View.MeasureSpec.makeMeasureSpec(360, View.MeasureSpec.EXACTLY),
            View.MeasureSpec.makeMeasureSpec(240, View.MeasureSpec.EXACTLY))
        panel.layout(0, 0, 360, 240)
        val controls = panel.getChildAt(1) as ViewGroup
        assertTrue(controls.left >= 0 && controls.right <= panel.width)
        for (i in 0 until 3) {
            val button = controls.getChildAt(i) as Button
            assertTrue(button.isShown || button.visibility == View.VISIBLE)
            assertTrue(button.width > 0)
            assertTrue(button.right <= controls.width)
        }
        (controls.getChildAt(1) as Button).performClick()
        assertEquals(2, cancelled)
    }

    @Test fun doubleTapChoosesFullScreenAndAnInterruptedGestureNeverSubmits() = instrument.runOnMainSync {
        var full = 0
        var translated = 0
        val picker = RegionPickerView(context, null, {}, { full++ }, skipAdjustment = true)
        picker.layout(0, 0, 800, 1000)
        picker.onDrawingComplete = { translated++ }
        val start = SystemClock.uptimeMillis()
        fun tap(time: Long) {
            event(picker, MotionEvent.ACTION_DOWN, 100, 300, time)
            event(picker, MotionEvent.ACTION_UP, 100, 300, time + 10)
        }
        tap(start)
        tap(start + 80)
        assertEquals(1, full)
        event(picker, MotionEvent.ACTION_DOWN, 100, 200, start + 500)
        event(picker, MotionEvent.ACTION_MOVE, 500, 600, start + 520)
        event(picker, MotionEvent.ACTION_CANCEL, 500, 600, start + 530)
        assertNull(picker.currentRect())
        assertEquals(0, translated)
    }

    @Test fun rejectedSwipesAndLongPressesCannotClearASavedCaptureArea() = instrument.runOnMainSync {
        var clears = 0
        val picker = RegionPickerView(context, null, {}, { clears++ })
        picker.layout(0, 0, 800, 1000)
        var time = SystemClock.uptimeMillis()
        fun gesture(startX: Int, moveX: Int, duration: Long = 30) {
            event(picker, MotionEvent.ACTION_DOWN, startX, 300, time)
            event(picker, MotionEvent.ACTION_MOVE, moveX, 300, time + 10)
            event(picker, MotionEvent.ACTION_UP, 300, 300, time + duration)
            time += duration + 80
        }
        gesture(60, 300)
        gesture(300, 300)
        assertEquals("a horizontal swipe followed by a tap", 0, clears)
        gesture(300, 650)
        assertEquals("dragging back to the starting point", 0, clears)
        gesture(300, 300, ViewConfiguration.getLongPressTimeout().toLong() + 10)
        gesture(300, 300)
        assertEquals("a long press followed by a tap", 0, clears)
        gesture(300, 300)
        assertEquals("two ordinary taps", 1, clears)
    }

    @Test fun cancelledAdjustmentRestoresTheLastConfirmedRectangle() = instrument.runOnMainSync {
        val original = Rect(120, 100, 670, 720)
        val picker = RegionPickerView(context, original, {})
        picker.layout(0, 0, 800, 1000)
        val start = SystemClock.uptimeMillis()
        event(picker, MotionEvent.ACTION_DOWN, 350, 360, start)
        event(picker, MotionEvent.ACTION_MOVE, 390, 410, start + 30)
        assertNotEquals(original, picker.currentRect())
        event(picker, MotionEvent.ACTION_CANCEL, 390, 410, start + 50)
        assertEquals(original, picker.currentRect())
        assertEquals(RegionPickerView.Mode.ADJUSTING, picker.currentMode())
    }

    @Test fun secondFingerCancelsQuickSelectionUntilTheNextFreshPress() = instrument.runOnMainSync {
        val submitted = mutableListOf<Rect>()
        val picker = RegionPickerView(context, null, {}, skipAdjustment = true)
        picker.layout(0, 0, 800, 1000)
        picker.onDrawingComplete = { submitted += it }
        val start = SystemClock.uptimeMillis()
        event(picker, MotionEvent.ACTION_DOWN, 100, 200, start)
        event(picker, MotionEvent.ACTION_MOVE, 350, 600, start + 10)
        val pointers = Array(2) { MotionEvent.PointerProperties().apply { id = it } }
        val coords = Array(2) { MotionEvent.PointerCoords().apply { x = 350f + 50f * it; y = 600f } }
        for (action in intArrayOf(MotionEvent.ACTION_POINTER_DOWN, MotionEvent.ACTION_POINTER_UP)) {
            val touch = MotionEvent.obtain(start, start + 20, action or (1 shl MotionEvent.ACTION_POINTER_INDEX_SHIFT),
                2, pointers, coords, 0, 0, 1f, 1f, 0, 0, 0, 0)
            try { assertTrue(picker.dispatchTouchEvent(touch)) } finally { touch.recycle() }
        }
        event(picker, MotionEvent.ACTION_UP, 350, 600, start + 40)
        assertTrue(submitted.isEmpty())
        assertNull(picker.currentRect())
        drag(picker, 100, 200, 400, 650)
        assertEquals(listOf(Rect(100, 200, 400, 650)), submitted)
    }
}
