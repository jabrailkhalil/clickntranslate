package dev.clickn.translate.overlay

import android.content.res.ColorStateList
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.view.View
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import java.io.File
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class OverlayTypographyDeviceTest {
    @Test fun outlinedTextRetainsPressedAndDisabledColorsAfterANativeDraw() {
        val instrument = InstrumentationRegistry.getInstrumentation()
        instrument.runOnMainSync {
            val colors = ColorStateList(arrayOf(intArrayOf(-android.R.attr.state_enabled),
                intArrayOf(android.R.attr.state_pressed), intArrayOf()), intArrayOf(Color.GRAY, Color.YELLOW, Color.WHITE))
            val text = StyledTranslationTextView(instrument.targetContext)
            text.setTextColor(colors)
            text.setTranslationText("مَلَك · 日本語")
            text.configureOutline(3f, Color.BLACK)
            val width = View.MeasureSpec.makeMeasureSpec(340, View.MeasureSpec.EXACTLY)
            val height = View.MeasureSpec.makeMeasureSpec(80, View.MeasureSpec.EXACTLY)
            text.measure(width, height)
            text.layout(0, 0, 340, 80)
            val frame = Bitmap.createBitmap(340, 80, Bitmap.Config.ARGB_8888)
            try {
                text.draw(Canvas(frame))
                assertSame(colors, text.textColors)
                text.isPressed = true
                assertEquals(Color.YELLOW, text.currentTextColor)
                text.isEnabled = false
                assertEquals(Color.GRAY, text.currentTextColor)
            } finally { frame.recycle() }
        }
    }

    @Test fun nativeVerticalMeasurementAndPaintingKeepArabicVowelsAndEmojiTogether() {
        val ink = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.BLACK; textSize = 40f }
        val base = VerticalTextDrawer.measure("مか", ink, 0)
        assertEquals(base, VerticalTextDrawer.measure("مَが", ink, 0))
        val one = VerticalTextDrawer.measure("日", ink, 0)
        assertEquals(one, VerticalTextDrawer.measure("👩🏽‍💻", ink, 0))
        val surface = Bitmap.createBitmap(190, 180, Bitmap.Config.ARGB_8888)
        try {
            surface.eraseColor(Color.WHITE)
            VerticalTextDrawer.draw(Canvas(surface), "مَが👩🏽‍💻\n日本", ink, 190f, 180f)
            val pixels = IntArray(190 * 180)
            surface.getPixels(pixels, 0, 190, 0, 0, 190, 180)
            assertTrue(pixels.any { it != Color.WHITE })
            val target = InstrumentationRegistry.getInstrumentation().targetContext.filesDir
            File(target, "qa-overlay-vertical-graphemes.png").outputStream().use { assertTrue(surface.compress(Bitmap.CompressFormat.PNG, 100, it)) }
        } finally { surface.recycle() }
    }
}
