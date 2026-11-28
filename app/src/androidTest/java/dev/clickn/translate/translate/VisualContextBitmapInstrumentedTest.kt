package dev.clickn.translate.translate

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Rect
import android.util.Base64
import androidx.test.ext.junit.runners.AndroidJUnit4
import dev.clickn.translate.data.RenderMode
import dev.clickn.translate.ocr.TextBlock
import java.security.MessageDigest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class VisualContextBitmapInstrumentedTest {
    @Test
    fun encodedJpegKeepsItsAspectRatioAndUsesTheOriginalScreenCoordinates() {
        val bitmap = Bitmap.createBitmap(800, 1600, Bitmap.Config.ARGB_8888)
        try {
            bitmap.eraseColor(0xff336699.toInt())
            val blocks = listOf(
                TextBlock(" ", Rect(0, 0, 1, 1)),
                TextBlock("exact OCR", Rect(-20, 800, 400, 1400)),
                TextBlock("one pixel", Rect(798, 1598, 799, 1599)),
            )
            val visual = requireNotNull(RuntimeTranslationVisualContextFactory.create(bitmap, blocks, RenderMode.BLOCKS, false))
            assertEquals(listOf(2, 3), visual.items.map { it.id })
            val box = visual.items.first()
            assertEquals(listOf(0, 500, 500, 875), listOf(box.left, box.top, box.right, box.bottom))
            val tiny = visual.items.last()
            assertTrue(tiny.right > tiny.left && tiny.bottom > tiny.top)
            val bytes = Base64.decode(visual.base64Data, Base64.NO_WRAP)
            assertEquals(bytes.size, visual.byteCount)
            assertEquals(visual.sha256, MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) })
            val metadata = BitmapFactory.Options().apply { inJustDecodeBounds = true }
            BitmapFactory.decodeByteArray(bytes, 0, bytes.size, metadata)
            assertEquals("image/jpeg", metadata.outMimeType)
            assertEquals(768, metadata.outWidth)
            assertEquals(1536, metadata.outHeight)
            assertEquals(metadata.outWidth, visual.width)
            assertEquals(metadata.outHeight, visual.height)
            assertFalse(bitmap.isRecycled)
        } finally {
            bitmap.recycle()
        }
    }

    @Test
    fun aBoxOutsideTheScreenshotOrARecycledBitmapCanFallBackToText() {
        val bitmap = Bitmap.createBitmap(50, 50, Bitmap.Config.ARGB_8888)
        try {
            val outside = TextBlock("still translate this line", Rect(100, 90, 120, 140))
            assertNull(RuntimeTranslationVisualContextFactory.create(bitmap, listOf(outside), RenderMode.FLOATING_WINDOW, false))
            assertFalse(bitmap.isRecycled)
        } finally {
            bitmap.recycle()
        }
        val valid = TextBlock("text", Rect(0, 0, 20, 20))
        assertNull(RuntimeTranslationVisualContextFactory.create(bitmap, listOf(valid), RenderMode.BLOCKS, false))
    }
}
