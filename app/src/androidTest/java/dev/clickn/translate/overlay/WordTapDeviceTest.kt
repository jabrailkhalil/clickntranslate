package dev.clickn.translate.overlay

import android.graphics.Rect
import android.graphics.Typeface
import android.os.SystemClock
import android.util.TypedValue
import android.view.MotionEvent
import android.view.View
import android.widget.TextView
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class WordTapDeviceTest {
    private val instrumentation = InstrumentationRegistry.getInstrumentation()

    @Test fun rightHalfOfTheLastLetterStillBelongsToTheWord() = checkTap("hello readers", 4.85f, "hello")

    @Test fun spaceNextToTheFollowingWordIsNotPartOfIt() = checkTap("hello readers", 5.85f, null)

    @Test fun punctuationAfterAWordDoesNotSubmitALookup() = checkTap("hello!", 5.15f, null)

    @Test fun indentedSecondLineAnchorsBelowTheFirst() = checkTap("Read\n  hello!", 4.85f, "hello")

    @Test fun previewInAnArabicParagraphCoversTheEnglishWord() = checkTap("مرحبا hello بكم", 2.5f, "hello")

    @Test fun wordBrokenAcrossLinesAnchorsAtTheTappedFragment() {
        val longWord = "hello".repeat(12)
        checkTap(longWord, 2.5f, longWord)
    }

    private fun checkTap(source: String, column: Float, expected: String?) = instrumentation.runOnMainSync {
        val label = TextView(instrumentation.targetContext).apply {
            typeface = Typeface.MONOSPACE
            setTextSize(TypedValue.COMPLEX_UNIT_PX, 32f)
            textDirection = View.TEXT_DIRECTION_FIRST_STRONG
            setPadding(12, 8, 24, 16)
            text = source
            measure(View.MeasureSpec.makeMeasureSpec(640, View.MeasureSpec.EXACTLY),
                View.MeasureSpec.makeMeasureSpec(120, View.MeasureSpec.EXACTLY))
            layout(0, 0, measuredWidth, measuredHeight)
        }
        val layout = label.layout
        val start = source.indexOf("hello")
        val line = layout.getLineForOffset(start)
        val advance = layout.getPrimaryHorizontal(start + 2) - layout.getPrimaryHorizontal(start + 1)
        assertTrue(advance > 0)
        // Use internal Latin carets. At a bidi boundary the primary caret can be on the other side.
        val left = label.totalPaddingLeft + layout.getPrimaryHorizontal(start + 1) - advance
        val x = left + column * advance
        val y = label.totalPaddingTop + (layout.getLineTop(line) + layout.getLineBottom(line)) / 2f
        val results = mutableListOf<Pair<FloatingEnglishWordHit, Rect>?>()
        label.observeWordTaps { results += it }
        val now = SystemClock.uptimeMillis()
        for (action in intArrayOf(MotionEvent.ACTION_DOWN, MotionEvent.ACTION_UP)) {
            val event = MotionEvent.obtain(now, now + action * 30, action, x, y, 0)
            try { label.dispatchTouchEvent(event) } finally { event.recycle() }
        }
        assertEquals(1, results.size)
        val result = results.single()
        assertEquals(expected, result?.first?.word)
        if (result != null) {
            assertEquals(left, result.second.left.toFloat(), 1.5f)
            val visibleEnd = minOf(result.first.end, layout.getLineEnd(line))
            assertEquals(left + (visibleEnd - start) * advance, result.second.right.toFloat(), 1.5f)
            assertTrue(result.second.contains(x.toInt(), y.toInt()))
        }
    }
}
