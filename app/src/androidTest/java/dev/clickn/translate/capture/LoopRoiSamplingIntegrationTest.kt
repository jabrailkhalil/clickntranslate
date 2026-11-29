package dev.clickn.translate.capture

import android.graphics.Bitmap
import android.graphics.Color
import android.graphics.Matrix
import androidx.test.ext.junit.runners.AndroidJUnit4
import kotlin.math.abs
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class LoopRoiSamplingIntegrationTest {
    @Test fun anExplicitCropNeverReturnsPixelsOutsideItsIntersection() {
        val source = Bitmap.createBitmap(128, 64, Bitmap.Config.ARGB_8888)
        val pixels = IntArray(source.width * source.height) { position ->
            Color.rgb(position % source.width, position / source.width, 179)
        }
        source.setPixels(pixels, 0, 128, 0, 0, 128, 64)
        try {
            assertSame(source, selectedCaptureBitmap(source, null))
            assertSame(source, selectedCaptureBitmap(source, CaptureRegion(0, 0, 128, 64)))
            for (region in listOf(CaptureRegion(129, 16, 150, 50), CaptureRegion(-40, 10, -10, 36),
                CaptureRegion(120, 3, 138, 32), CaptureRegion(1, 56, 34, 78), CaptureRegion(40, 12, 34, 44))) {
                assertNull(region.toString(), selectedCaptureBitmap(source, region))
            }
            val clipped = requireNotNull(selectedCaptureBitmap(source, CaptureRegion(-6, 11, 9, 20)))
            try {
                assertEquals(9, clipped.width)
                assertEquals(9, clipped.height)
                assertEquals(source.getPixel(0, 11), clipped.getPixel(0, 0))
                assertEquals(source.getPixel(8, 19), clipped.getPixel(8, 8))
            } finally { clipped.recycle() }

            val rightEdge = CaptureRegion(111, 27, 128, 54)
            val landscape = requireNotNull(selectedCaptureBitmap(source, rightEdge))
            try { assertEquals(source.getPixel(111, 27), landscape.getPixel(0, 0)) }
            finally { landscape.recycle() }
            val portrait = Bitmap.createBitmap(source, 0, 0, 128, 64, Matrix().apply { setRotate(90f) }, false)
            try {
                assertEquals(64, portrait.width)
                assertEquals(128, portrait.height)
                assertNull("The old right edge is outside the rotated frame", selectedCaptureBitmap(portrait, rightEdge))
                assertSame(portrait, selectedCaptureBitmap(portrait, null))
            } finally { portrait.recycle() }
            assertFalse(source.isRecycled)
        } finally { source.recycle() }
    }

    @Test fun repairedOcrMatchesTheHalfTurnUsingAndroidRectCoordinates() {
        val width = 74
        val height = 101
        val source = dev.clickn.translate.ocr.TextBlock("word", android.graphics.Rect(5, 9, 19, 27))
        for (angle in listOf(0, 90, 180, 270)) for (scale in listOf(1, 2)) {
            val modelWidth = CaptureContentOrientationPolicy.rotatedWidth(width, height, angle)
            val modelHeight = CaptureContentOrientationPolicy.rotatedHeight(width, height, angle)
            val frame = dev.clickn.translate.service.CaptureMaskFrame(width, height, modelWidth * scale,
                modelHeight * scale, angle, scale.toFloat())
            val first = frame.toOcr(listOf(source)).single().boundingBox
            val reread = frame.halfTurn().toOcr(listOf(source)).single().boundingBox
            assertEquals("angle=$angle scale=$scale",
                android.graphics.Rect(modelWidth - first.right, modelHeight - first.bottom, modelWidth - first.left, modelHeight - first.top),
                reread)
        }
    }

    @Test fun androidFullImageCropKeepsItsOriginalUsableAfterRecognitionAndCancellation() {
        val writable = Bitmap.createBitmap(64, 32, Bitmap.Config.ARGB_8888)
        writable.eraseColor(android.graphics.Color.MAGENTA)
        val input = requireNotNull(writable.copy(Bitmap.Config.ARGB_8888, false))
        writable.recycle()
        try {
            for (cancelled in listOf(false, true)) {
                try {
                    dev.clickn.translate.service.useCaptureDerivative(input,
                        { Bitmap.createBitmap(it, 0, 0, it.width, it.height) }, Bitmap::recycle) { area ->
                        assertEquals(android.graphics.Color.MAGENTA, area.getPixel(1, 1))
                        if (cancelled) throw kotlinx.coroutines.CancellationException("ROI cancelled")
                    }
                } catch (failure: kotlinx.coroutines.CancellationException) {
                    assertTrue(cancelled)
                }
                assertFalse(input.isRecycled)
                assertEquals(android.graphics.Color.MAGENTA, input.getPixel(1, 1))
            }
        } finally { input.recycle() }
    }

    @Test fun combinedCropAndScaleSamplesTheSelectedRegionAndKeepsTheCallerBitmap() {
        val input = Bitmap.createBitmap(187, 93, Bitmap.Config.ARGB_8888)
        val pixels = IntArray(input.width * input.height) { index ->
            val x = index % input.width
            val y = index / input.width
            val level = (x * 7 + y * 3) and 255
            0xff000000.toInt() or (level * 0x010101)
        }
        input.setPixels(pixels, 0, input.width, 0, 0, input.width, input.height)
        try {
            val areas = listOf(LoopTextRect(0,0,187,93), LoopTextRect(15,9,141,75), LoopTextRect(8,10,104,58))
            for (area in areas) {
                val output = requireNotNull(LoopRoiVisualFingerprintFactory.create(input, area, 4))
                assertEquals(area, output.roi)
                assertEquals(96*48, output.luminance.size)
                val cropped = Bitmap.createBitmap(input, area.left, area.top, area.right-area.left, area.bottom-area.top)
                val expected = Bitmap.createScaledBitmap(cropped, 96, 48, true)
                try {
                    val reference = IntArray(96 * 48)
                    expected.getPixels(reference, 0, 96, 0, 0, 96, 48)
                    val meanDifference = reference.indices.sumOf { abs((reference[it] and 255) - (output.luminance[it].toInt() and 255)) } /
                        reference.size.toDouble()
                    // Vendor Skia filters may round the sample directly at a clipped edge differently.
                    assertTrue("mean luminance difference for $area was $meanDifference", meanDifference <= 1.0)
                } finally {
                    if (expected !== cropped && expected !== input) expected.recycle()
                    if (cropped !== input) cropped.recycle()
                }
                assertFalse(input.isRecycled)
            }
        } finally { input.recycle() }
    }
}
