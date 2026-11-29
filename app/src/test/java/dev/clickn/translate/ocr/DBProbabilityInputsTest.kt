package dev.clickn.translate.ocr

import org.junit.Assert.*
import org.junit.Test

class DBProbabilityInputsTest {
    private fun detect(map: Array<FloatArray>, scale: Float = 1f) =
        DBPostprocessor.extractQuads(map, scale, 1f, .45f, .5f, 1f)
    @Test fun missingOrMalformedDetectorOutputHasNoBoxes() {
        assertTrue(detect(emptyArray()).isEmpty())
        assertTrue(detect(arrayOf(floatArrayOf())).isEmpty())
        assertTrue(detect(arrayOf(floatArrayOf(1f,1f), floatArrayOf(1f))).isEmpty())
        assertTrue(detect(Array(15) { FloatArray(15) { Float.NaN } }).isEmpty())
        assertTrue(detect(Array(15) { FloatArray(15) { Float.POSITIVE_INFINITY } }).isEmpty())
        assertTrue(detect(Array(15) { FloatArray(15) { 1f } }, Float.NaN).isEmpty())
    }
    @Test fun separatedSubthresholdComponentsKeepTheirOwnAreaBudget() {
        val rows = Array(10) { FloatArray(25) }
        for (y in 1..3) for (x in 0..3) { rows[y][x] = 1f; rows[y][15+x] = 1f }
        assertTrue(detect(rows).isEmpty())
    }
}
