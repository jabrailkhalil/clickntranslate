package dev.clickn.translate.ocr

import java.nio.FloatBuffer
import org.junit.Assert.*
import org.junit.Test

class PaddlePackedInputTest {
    @Test fun detectorAndPaddedBatchInputAreByteForByteEqualAcrossStripes() {
        val id = FloatArray(256) { it.toFloat() }
        val green = FloatArray(256) { it / 255f - .456f }
        val red = FloatArray(256) { it / 1000f }
        val rng = kotlin.random.Random(38)
        for ((width, height, stride) in listOf(Triple(1, 1, 17), Triple(63, 7, 63), Triple(99, 189, 183), Triple(3200, 48, 3200))) {
            val pixels = IntArray(width * height) { rng.nextInt() }
            val area = stride * height
            val out = FloatArray(3 * area + 4) { -27f }
            val expected = FloatArray(out.size)
            expected[0] = -27f; expected[1] = -27f; expected[out.size - 2] = -27f; expected[out.size - 1] = -27f
            for ((i, color) in pixels.withIndex()) {
                val p = 2 + i / width * stride + i % width
                expected[p] = id[color and 255]
                expected[p + area] = green[color ushr 8 and 255]
                expected[p + 2 * area] = red[color ushr 16 and 255]
            }
            packPaddlePixels(FloatBuffer.wrap(out), 2, width, height, stride, id, green, red) { y, count, target ->
                pixels.copyInto(target, startIndex = y * width, endIndex = (y + count) * width)
            }
            assertArrayEquals(expected, out, 0f)
        }
    }

    @Test fun readingArabicCtcKeepsEvidenceAndConsumesOnlyItsOwnBatch() {
        val alphabet = listOf("ب", "َ", "ً")
        val rows = listOf(floatArrayOf(0f, .9f, .1f, 0f, 0f, 0f), floatArrayOf(0f, 0f, .5f, .2f, 0f, 0f),
            floatArrayOf(0f, 0f, .8f, .15f, 0f, 0f), floatArrayOf(1f,0f,0f,0f,0f,0f),
            floatArrayOf(0f,0f,.6f,.1f,0f,0f), floatArrayOf(0f,0f,0f,0f,.7f,0f),
            floatArrayOf(0f,0f,0f,0f,0f,.8f))
        val input = FloatBuffer.wrap(rows.flatMap { it.toList() }.toFloatArray())
        val arabic = decodePaddleScores(input, 5, FloatArray(6), alphabet, true, 3)
        assertEquals(listOf("ب","َ","َ"), arabic.tokens.map { it.text })
        assertEquals(listOf(0,1,4), arabic.tokens.map { it.step })
        assertEquals(.8f, arabic.tokens[1].peakConfidence, 0f)
        assertEquals(.2f, arabic.tokens[1].fathatanScore, 0f)
        assertEquals((.9f + .5f + .6f) / 3, arabic.confidence, 0f)
        val next = decodePaddleScores(input, 2, FloatArray(6), alphabet, false, 0)
        assertEquals(" ", next.text)
        assertEquals(1, next.unknown)
        assertEquals(2, next.nonBlank)
        assertEquals(0, input.remaining())
    }

    @Test fun nonFiniteCellsAndChangingFirstClassCannotDropAValidToken() {
        val scores = FloatBuffer.wrap(floatArrayOf(Float.NaN, .75f, .1f, Float.NEGATIVE_INFINITY,Float.NaN,Float.NaN))
        val out = decodePaddleScores(scores, 2, FloatArray(3), listOf("A"), false, 0)
        assertEquals("A", out.text)
        assertEquals(.75f, out.confidence, 0f)
    }
    @Test fun detectionOutputNeedsOneCompleteScalarMapAndRespectsBufferPosition() {
        val input = FloatBuffer.wrap(floatArrayOf(-1f, .2f, .3f, .7f, .9f)).apply { position(1) }
        val result = unpackPaddleHeatmap(input, longArrayOf(1,1,2,2))
        assertArrayEquals(floatArrayOf(.2f,.3f), result[0], 0f)
        assertArrayEquals(floatArrayOf(.7f,.9f), result[1], 0f)
        assertEquals(0, input.remaining())
        assertTrue(unpackPaddleHeatmap(input, longArrayOf(1,1,0,0)).isEmpty())
        assertThrows(IllegalArgumentException::class.java) { unpackPaddleHeatmap(input, longArrayOf(1,1,2,2)) }
        assertThrows(IllegalArgumentException::class.java) { unpackPaddleHeatmap(input, longArrayOf(3,2,0,0)) }
    }
    @Test fun cancellationDuringWarpReleasesEarlierCropsAndNeverEntersRecognition() {
        val closed = mutableListOf<Int>()
        assertThrows(java.util.concurrent.CancellationException::class.java) {
            withPaddleCrops(listOf(0,1,2,3), { i -> when (i) {
                1 -> null
                3 -> throw java.util.concurrent.CancellationException()
                else -> i
            } }, closed::add) { throw AssertionError("Recognition cannot start with a cancelled capture") }
        }
        assertEquals(listOf(2,0), closed)
    }
}
