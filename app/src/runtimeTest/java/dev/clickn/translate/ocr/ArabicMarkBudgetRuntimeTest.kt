package dev.clickn.translate.ocr

import android.graphics.Bitmap
import android.graphics.Color
import android.graphics.PointF
import android.app.Application
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

/** Exercise both word recovery passes against real pixels, with deterministic CTC readings. */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = Application::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class ArabicMarkBudgetRuntimeTest {
    private fun box(x: Float, y: Float, r: Float, b: Float) =
        DBPostprocessor.Quad(PointF(x, y), PointF(r, y), PointF(r, b), PointF(x, b))

    private fun reading(text: String, endScore: Float = .95f) =
        PaddleRecognitionCandidate(text, .95f, PaddleCropOrientation.ORIGINAL, targetWidth = 54,
            ctcSteps = 10, ctcTokens = text.reversed().mapIndexed { i, c ->
                PaddleCtcToken(c.toString(), i * 2 + 1, if (i == 0) endScore else .95f)
            })

    private fun withCard(test: (Bitmap, Int) -> Unit) {
        val image = Bitmap.createBitmap(110, 82, Bitmap.Config.ARGB_8888)
        try {
            for (dark in listOf(false, true)) {
                image.eraseColor(if (dark) Color.BLACK else Color.WHITE)
                test(image, if (dark) Color.WHITE else Color.BLACK)
            }
        } finally {
            image.recycle()
        }
    }

    @Test fun weakFathaNeverTurnsIntoAKasraWhenTheTwoCropsDisagree() = withCard { image, ink ->
        val quad = box(20f, 21f, 74f, 61f)
        for (x in 18..72) image.setPixel(x, 54, ink)
        for (y in 29..54) image.setPixel(50, y, ink)
        for (x in 43..54) {
            val y = 21 - (x - 43) / 2
            image.setPixel(x, y, ink)
            image.setPixel(x, y + 1, ink)
        }
        val budget = ArabicWordMarks.Budget()
        val crops = mutableListOf<Bitmap>()
        fun refine(confirmation: String) = ArabicWordMarks.refine(
            image, quad, reading("مَلكَ", .38f), budget, {},
        ) { crop, provisional ->
            crops.add(crop)
            reading(if (provisional) "مَلَك" else confirmation)
        }.text
        assertEquals("مَلكَ", refine("مَلِك"))
        assertEquals("مَلَك", refine("مَلَك"))
        assertTrue(budget.exhausted)
        assertEquals("مَلكَ", refine("مَلَك"))
        assertEquals(4, crops.size)
        assertTrue(crops.all { it.isRecycled })
    }

    @Test fun detachedMarkRequiresAgreementAndSharesTheLeadingLetterBudget() = withCard { image, ink ->
        val boxes = mapOf(0 to box(20f, 24f, 80f, 64f), 1 to box(42f, 12f, 54f, 24f))
        for (x in 22..73) image.setPixel(x, 57, ink)
        for (y in 31..57) image.setPixel(47, y, ink)
        for (y in 13..15) for (x in 44..51) image.setPixel(x, y, ink)
        for (y in 19..21) for (x in listOf(44, 47, 50)) image.setPixel(x, y, ink)
        val original = reading("مَلَكَ")
        val separate = reading("E")
        val rows = mutableMapOf<Int, PaddleRecognitionCandidate?>(0 to original, 1 to separate)
        val budget = ArabicWordMarks.Budget()
        val crops = mutableListOf<Bitmap>()
        fun join(confirm: String) = ArabicWordMarks.rejoinDetachedMark(image, boxes, rows, budget, {}) {
            index, crop, provisional ->
            assertEquals(0, index)
            crops.add(crop)
            reading(if (provisional) "مَلَّكَ" else confirm)
        }
        join("مَلِّكَ")
        assertSame(original, rows[0])
        assertSame(separate, rows[1])
        assertFalse(budget.exhausted)
        join("مَلَّكَ")
        assertEquals("مَلَّكَ", rows[0]?.text)
        assertEquals(1, rows[0]?.attachedMark?.index)
        assertNull(rows[1])
        assertTrue(budget.exhausted)
        assertEquals(4, crops.size)
        assertTrue(crops.all { it.isRecycled })
        val line = reading("قرأ ثم")
        assertSame(line, ArabicWordMarks.restoreInitial(image, boxes.getValue(0), line, budget,
            { error("No more crop work permitted") }) { _, _ -> error("Budget exhausted") })
    }
}
