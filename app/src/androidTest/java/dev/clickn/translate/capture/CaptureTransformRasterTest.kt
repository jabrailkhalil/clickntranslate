package dev.clickn.translate.capture

import android.graphics.Bitmap
import android.graphics.Rect
import androidx.test.ext.junit.runners.AndroidJUnit4
import dev.clickn.translate.ocr.BubbleClusterer.IntRect
import dev.clickn.translate.ocr.ShapeAwareBubblePatch
import dev.clickn.translate.ocr.TextBlock
import org.junit.Assert.assertEquals
import org.junit.Assert.assertSame
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class CaptureTransformRasterTest {
    @Test
    fun rotatedPixelsAgreeWithTextBoxesAndClippedRepairPatches() {
        val width = 13
        val height = 7
        val input = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888)
        try {
            for (y in 0 until height) for (x in 0 until width) {
                input.setPixel(x, y, 0xff000000.toInt() or ((x + 1) shl 8) or (y + 1))
            }
            for (angle in listOf(0, 90, 180, 270)) {
                val rotated = CaptureContentOrientationPolicy.rotateForOcr(input, angle)
                try {
                    if (angle == 0) assertSame(input, rotated)
                    val w = rotated.width
                    val h = rotated.height
                    val b = IntRect(-1, -2, w + 1, h + 2)
                    val pixels = IntArray(b.width * b.height)
                    for (y in 0 until h) for (x in 0 until w) {
                        pixels[(y - b.top) * b.width + x - b.left] = rotated.getPixel(x, y)
                    }
                    val patch = ShapeAwareBubblePatch(null, b, pixels, 1f, listOf(1), ShapeAwareBubblePatch.Role.TEXT_BACKGROUND)
                    val restored = CaptureContentOrientationPolicy.mapPatchesToOriginal(listOf(patch), width, height, angle).single()
                    assertEquals(IntRect(0, 0, width, height), restored.bounds)
                    for (y in 0 until height) for (x in 0 until width) {
                        assertEquals(input.getPixel(x, y), restored.pixels[y * width + x])
                        val cell = Rect(x, y, x + 1, y + 1)
                        val block = TextBlock("x", cell, sourceBoxes = listOf(cell))
                        val mapped = CaptureContentOrientationPolicy.mapBlocksToOcr(listOf(block), width, height, angle).single()
                        val sample = mapped.boundingBox
                        assertEquals(input.getPixel(x, y), rotated.getPixel(sample.left, sample.top))
                        val original = CaptureContentOrientationPolicy.mapBlocksToOriginal(listOf(mapped), width, height, angle).single()
                        assertEquals(cell, original.boundingBox)
                        assertEquals(listOf(cell), original.sourceBoxes)
                    }
                } finally {
                    if (rotated !== input) rotated.recycle()
                }
            }
        } finally {
            input.recycle()
        }
    }
}
