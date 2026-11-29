package dev.clickn.translate.overlay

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
        assertFalse(lookupTapDuration(-1, 500))
        assertTrue(lookupTapDuration(90, 500))
        assertTrue(lookupTapDuration(499, 500))
        assertFalse(lookupTapDuration(500, 500))
        assertFalse(lookupTapDuration(950, 500))
    }
}
