package dev.clickn.translate.capture

import android.graphics.Bitmap
import android.graphics.Rect
import androidx.test.ext.junit.runners.AndroidJUnit4
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class FrameFingerprintRasterTest {
    @Test fun sampleAndHashRespectClippingAndKeepTheCaptureAlive() {
        for ((w, h) in listOf(1 to 1, 13 to 43, 96 to 96, 141 to 107)) {
            val source = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888)
            val argb = IntArray(w * h) { 0xff000000.toInt() or ((it * 60137 + 112991) and 0xffffff) }
            source.setPixels(argb, 0, w, 0, 0, w, h)
            val scaled = Bitmap.createScaledBitmap(source, 96, 96, true)
            try {
                val rectangles = listOf(null, Rect(-9, -3, 1, h + 3), Rect(2, 1, w - 1, h / 2),
                    Rect(-2, -1, w, h), Rect(w, 0, w + 2, h), Rect(3, 1, 2, h - 1))
                for (rect in rectangles) {
                    val before = rect?.let(::Rect)
                    val actual = LoopFrameFingerprintFactory.create(source, 71, rect)
                    val mask = Rect(0, 0, w, h).takeIf { rect != null && !rect.isEmpty && it.intersect(rect) }
                    var hash = 0xcbf29ce484222325uL.toLong()
                    fun feed(value: Int) { hash = 1099511628211L * (hash xor Integer.toUnsignedLong(value)) }
                    feed(w)
                    feed(h)
                    for (y in 0 until h) for (x in 0 until w) feed(if (mask?.contains(x, y) == true) 0 else argb[y * w + x])
                    assertEquals(hash, actual.exactHash)
                    val expected = ByteArray(96 * 96) { index ->
                        val x = index % 96
                        val y = index / 96
                        val excluded = mask != null && x * w < mask.right * 96 && (x + 1) * w > mask.left * 96 &&
                            y * h < mask.bottom * 96 && (y + 1) * h > mask.top * 96
                        val p = scaled.getPixel(x, y)
                        if (excluded) 0 else ((77 * (p shr 16 and 255) + 150 * (p shr 8 and 255) + 29 * (p and 255)) / 256).toByte()
                    }
                    assertArrayEquals(expected, actual.luminanceSample)
                    assertEquals(before, rect)
                }
                val seen = LoopFrameFingerprintFactory.createObservation(source, 32, listOf(Rect(0, 0, w, h)))
                assertEquals(32, seen.contextId)
                assertFalse(seen.visible.any { it })
                assertArrayEquals(LoopFrameFingerprintFactory.create(source, 71).luminanceSample, seen.luminance)
                assertFalse(source.isRecycled)
            } finally {
                if (scaled !== source) scaled.recycle()
                source.recycle()
            }
        }
    }
}
