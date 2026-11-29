package dev.clickn.translate.ocr

import org.junit.Assert.assertEquals
import org.junit.Test

class BitmapPreprocessorHistogramTest {
    @Test fun flatAndEmptyFramesPreserveTheNeutralCutoff() {
        for (value in listOf(0, 12, 127, 223, 255)) {
            assertEquals(127, BitmapPreprocessor.otsuThreshold(IntArray(256).apply { this[value] = 42 }))
        }
        assertEquals(127, BitmapPreprocessor.otsuThreshold(IntArray(256)))
    }

    @Test fun cleanTextUsesFirstMaximumAndIncludesEveryDarkTone() {
        val tones = IntArray(256).apply {
            this[6] = 300
            this[24] = 130
            this[215] = 140
            this[253] = 600
        }
        assertEquals(24, BitmapPreprocessor.otsuThreshold(tones))
        assertEquals(24, BitmapPreprocessor.otsuThreshold(IntArray(256) { tones[it] * 1000 }))
    }
}
