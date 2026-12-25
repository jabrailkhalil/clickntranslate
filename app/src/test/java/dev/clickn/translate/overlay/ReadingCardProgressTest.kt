package dev.clickn.translate.overlay

import dev.clickn.translate.util.TapGesture
import org.junit.Assert.*
import org.junit.Test

class ReadingCardProgressTest {
    @Test fun streamsWaitForTheLastEventAndExtractionStopsOnRecognition() {
        val initial = ReadingCardProgress.result(true)
        assertEquals(ReadingCardProgress.WAITING, initial.recognized(false))
        assertEquals(ReadingCardProgress.COMPLETE, initial.recognized(true))
        val partial = initial.fragment(false)
        assertEquals(ReadingCardProgress.STREAMING, partial)
        assertEquals(ReadingCardProgress.STREAMING, partial.fragment(false))
        assertEquals(ReadingCardProgress.COMPLETE, partial.fragment(true))
        assertEquals(ReadingCardProgress.COMPLETE, ReadingCardProgress.result(false).fragment(false))
    }
    @Test fun dictionaryCanFinishWithoutTranslationOrAnotherCallback() {
        assertEquals(ReadingCardProgress.COMPLETE, ReadingCardProgress.result(loading = false))
        assertEquals(ReadingCardProgress.WAITING, ReadingCardProgress.result(loading = true))
    }
    @Test fun nativeLongPressSelectionIsNeverDispatchedAsDictionaryTap() {
        fun tap(elapsed: Long): Boolean {
            val gesture = TapGesture(8f, 500)
            gesture.begin(10f, 10f, 0)
            return gesture.end(10f, 10f, elapsed)
        }
        assertFalse(tap(-1))
        assertTrue(tap(90))
        assertTrue(tap(499))
        assertFalse(tap(500))
        assertFalse(tap(950))
    }
}
