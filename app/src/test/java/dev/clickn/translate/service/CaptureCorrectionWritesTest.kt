package dev.clickn.translate.service

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.test.runTest
import org.junit.Assert.*
import org.junit.Test

class CaptureCorrectionWritesTest {
    @Test fun writesEachRequestedChoiceAndReportsEachActualOutcome() = runTest {
        val reason = IllegalStateException("memory unavailable")
        var glossaryCalls = 0
        val partial = writeCaptureCorrection({ throw reason }, { glossaryCalls++ })
        assertEquals(CaptureCorrectionWrites(false, true, listOf(reason)), partial)
        assertEquals(1, glossaryCalls)
        assertEquals(CaptureCorrectionWrites(false, false, emptyList()), writeCaptureCorrection(null, null))
        assertEquals(CaptureCorrectionWrites(true, true, emptyList()), writeCaptureCorrection({}, {}))
        assertEquals(CaptureCorrectionWrites(true, false, listOf(reason)), writeCaptureCorrection({}, { throw reason }))
    }

    @Test fun cancellationNeverContinuesIntoTheSecondStore() = runTest {
        val stopped = CancellationException("leave")
        try {
            writeCaptureCorrection({ throw stopped }, { fail("unexpected glossary write") })
            fail()
        } catch (e: CancellationException) { assertSame(stopped, e) }
    }
}
