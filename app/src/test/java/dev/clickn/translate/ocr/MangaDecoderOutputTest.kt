package dev.clickn.translate.ocr

import java.nio.FloatBuffer
import org.junit.Assert.*
import org.junit.Test

class MangaDecoderOutputTest {
    @Test fun lastLogitsUseActualModelShapeAndLogicalBufferOrigin() {
        val cases = listOf(Triple(1, 1, 5), Triple(1, 7, 11), Triple(2, 3, 13), Triple(4, 48, 127))
        for ((batch, time, vocab) in cases) {
            val logits = Array(batch) { b -> Array(time) { t -> FloatArray(vocab) { v -> ((b + 5) * (t + 13) * (v + 41) % 137).toFloat() } } }
            val buffer = FloatBuffer.allocate(batch * time * vocab + 8)
            buffer.position(3)
            for (row in logits) for (step in row) buffer.put(step)
            buffer.limit(buffer.position())
            buffer.position(3)
            for (debug in listOf(false, true)) {
                val actual = mangaLastStepPredictions(buffer.asReadOnlyBuffer(), longArrayOf(batch.toLong(), time.toLong(), vocab.toLong()), batch, debug)
                assertEquals(logits.map { mangaTokenPrediction(it, debug) }, actual)
                assertEquals(3, buffer.position())
            }
        }
    }

    @Test fun malformedDimensionsAreRejectedWithoutReadingOtherRows() {
        val buffer = FloatBuffer.allocate(12)
        for (shape in listOf(longArrayOf(1, 3), longArrayOf(1, 0, 2), longArrayOf(2, 1, 3),
            longArrayOf(1, 5, 3), longArrayOf(1, Long.MAX_VALUE, 3))) {
            assertThrows(IllegalArgumentException::class.java) { mangaLastStepPredictions(buffer, shape, 1, false) }
        }
    }
}
