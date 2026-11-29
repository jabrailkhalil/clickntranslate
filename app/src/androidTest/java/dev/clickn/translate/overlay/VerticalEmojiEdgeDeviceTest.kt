package dev.clickn.translate.overlay

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Rect
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import java.io.File
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class VerticalEmojiEdgeDeviceTest {
    private fun blank(w: Int, h: Int) = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888).apply {
        eraseColor(Color.WHITE)
    }

    // Enlarging only the backing bitmap exposes ink that normally falls beyond a View or gallery tile.
    private fun render(text: String, paint: Paint, width: Int, height: Int, margin: Int, leftToRight: Boolean): Bitmap {
        val image = blank(width + margin * 2, height + margin * 2)
        val canvas = Canvas(image)
        canvas.translate(margin.toFloat(), margin.toFloat())
        VerticalTextDrawer.draw(canvas, text, paint, width.toFloat(), height.toFloat(), leftToRight)
        return image
    }

    private fun pixels(image: Bitmap) = IntArray(image.width * image.height).also {
        image.getPixels(it, 0, image.width, 0, 0, image.width, image.height)
    }

    private fun compareWithOverscan(tight: Bitmap, roomy: Bitmap, pad: Int, label: String, expectColor: Boolean) {
        val w = tight.width
        val h = tight.height
        val clipped = pixels(tight)
        val full = pixels(roomy)
        var outside = 0
        var touching = 0
        var differences = 0
        var ink = 0
        var chromatic = 0
        for (y in 0 until roomy.height) for (x in 0 until roomy.width) {
            val color = full[y * roomy.width + x]
            val cx = x - pad
            val cy = y - pad
            if (cx !in 0 until w || cy !in 0 until h) {
                if (color != Color.WHITE) outside++
                continue
            }
            if (color != clipped[cy * w + cx]) differences++
            if (color != Color.WHITE) {
                ink++
                if (maxOf(Color.red(color), Color.green(color), Color.blue(color)) -
                    minOf(Color.red(color), Color.green(color), Color.blue(color)) > 32) chromatic++
                if (cx == 0 || cy == 0 || cx == w - 1 || cy == h - 1) touching++
            }
        }
        assertEquals("$label pixels changed inside the cell", 0, differences)
        assertEquals("$label ink outside the logical cell", 0, outside)
        assertEquals("$label ink touches the outermost pixel of a tightly measured cell", 0, touching)
        assertTrue("$label lost its glyph", ink > w * h / 80)
        if (expectColor) assertTrue("$label must exercise a color font", chromatic > w * h / 35)
    }

    private fun compareToUnclippedNativeGlyph(cell: Bitmap, value: String, paint: Paint) {
        val reference = blank(cell.width * 4, cell.height * 4)
        try {
            Canvas(reference).drawText(value, cell.width.toFloat(), cell.height * 2f, paint)
            fun footprint(image: Bitmap): Rect {
                val bounds = Rect(image.width, image.height, 0, 0)
                val colors = pixels(image)
                for (y in 0 until image.height) for (x in 0 until image.width) {
                    val c = colors[y * image.width + x]
                    if (minOf(Color.red(c), Color.green(c), Color.blue(c)) >= 225) continue
                    bounds.left = minOf(bounds.left, x)
                    bounds.top = minOf(bounds.top, y)
                    bounds.right = maxOf(bounds.right, x + 1)
                    bounds.bottom = maxOf(bounds.bottom, y + 1)
                }
                assertFalse("Native glyph footprint is empty", bounds.isEmpty)
                return bounds
            }
            val complete = footprint(reference)
            val actual = footprint(cell)
            val ratio = complete.width().toFloat() / complete.height()
            // Bitmap strikes can round by one device pixel on either axis when scaled.
            assertEquals("The fitted glyph lost a side", ratio, actual.width().toFloat() / actual.height(),
                maxOf(.07f, 2.5f / actual.height()))
        } finally { reference.recycle() }
    }

    @Test fun colorSymbolsKeepAllNativePixelsAtEitherEdge() {
        for (size in listOf(24f, 40f, 63f)) {
            val paint = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.BLACK; textSize = size }
            for (value in listOf("👩🏽‍💻", "🇯🇵", "1️⃣")) for (leftToRight in listOf(true, false)) {
                val (w, h) = VerticalTextDrawer.measure(value, paint)
                val pad = 24
                val tight = render(value, paint, w, h, 0, leftToRight)
                val roomy = render(value, paint, w, h, pad, leftToRight)
                try {
                    compareWithOverscan(tight, roomy, pad, "$value at $size leftToRight=$leftToRight", expectColor = value == "👩🏽‍💻")
                    if (value == "👩🏽‍💻") compareToUnclippedNativeGlyph(tight, value, paint)
                    if (value == "👩🏽‍💻" && size == 40f && !leftToRight) saveComparison(tight, roomy, pad)
                } finally { tight.recycle(); roomy.recycle() }
            }
        }
    }

    @Test fun ordinaryArabicAndCjkKeepTheirOriginalPixelPositions() {
        val paint = Paint(Paint.ANTI_ALIAS_FLAG).apply { textSize = 40f; color = Color.BLACK }
        for (value in listOf("国", "が", "مَ")) for (ltr in listOf(true, false)) {
            val w = 140
            val h = 90
            val actual = render(value, paint, w, h, 0, ltr)
            val reference = blank(w, h)
            try {
                val column = maxOf(paint.textSize, paint.measureText("国"))
                val middle = if (ltr) column / 2 else w - column / 2
                Canvas(reference).drawText(value, middle - paint.measureText(value) / 2, -paint.fontMetrics.ascent, paint)
                assertArrayEquals("$value native placement, leftToRight=$ltr", pixels(reference), pixels(actual))
            } finally { actual.recycle(); reference.recycle() }
        }
    }

    private fun saveComparison(tight: Bitmap, roomy: Bitmap, pad: Int) {
        val zoom = 2
        val gap = 16
        val top = 28
        val tw = tight.width * zoom
        val left = 12
        val right = left + tw + gap
        val preview = blank(right + roomy.width * zoom + 12, top + roomy.height * zoom + 12)
        try {
            val canvas = Canvas(preview)
            val text = Paint(Paint.ANTI_ALIAS_FLAG).apply { textSize = 14f; color = Color.DKGRAY }
            canvas.drawText("Cell", left.toFloat(), 18f, text)
            canvas.drawText("With margin", right.toFloat(), 18f, text)
            val outline = Paint().apply { color = Color.LTGRAY; style = Paint.Style.STROKE; strokeWidth = 1f }
            val nearest = Paint().apply { isFilterBitmap = false }
            fun box(image: Bitmap, x: Int, inset: Int) {
                val dest = Rect(x, top, x + image.width * zoom, top + image.height * zoom)
                canvas.drawBitmap(image, null, dest, nearest)
                val g = inset * zoom
                canvas.drawRect((dest.left + g) - 1f, (dest.top + g) - 1f,
                    (dest.right - g) + 1f, (dest.bottom - g) + 1f, outline)
            }
            box(tight, left, 0)
            box(roomy, right, pad)
            val target = InstrumentationRegistry.getInstrumentation().targetContext.filesDir
            File(target, "qa-overlay-emoji-edge.png").outputStream().use { assertTrue(preview.compress(Bitmap.CompressFormat.PNG, 100, it)) }
        } finally { preview.recycle() }
    }
}
