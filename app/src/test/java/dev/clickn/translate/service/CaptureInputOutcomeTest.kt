package dev.clickn.translate.service

import dev.clickn.translate.trigger.FocusedInputReplaceResult
import kotlinx.coroutines.test.runTest
import kotlinx.coroutines.CancellationException
import org.junit.Assert.*
import org.junit.Test

class CaptureInputOutcomeTest {
    @Test fun verificationOnlyReadsTheTargetAfterItAcceptedTheAction() = runTest {
        for (result in FocusedInputReplaceResult.entries) for (verified in listOf(true, false)) {
            var reads = 0
            val outcome = inputReplacementOutcome(result) { reads++; verified }
            val expected = when (result) {
                FocusedInputReplaceResult.TARGET_CHANGED -> InputApplyOutcome.CHANGED
                FocusedInputReplaceResult.ACTION_REJECTED -> InputApplyOutcome.CLIPBOARD_REJECTED
                FocusedInputReplaceResult.SERVICE_UNAVAILABLE -> InputApplyOutcome.CLIPBOARD_DISCONNECTED
                FocusedInputReplaceResult.ACTION_ACCEPTED ->
                    if (verified) InputApplyOutcome.APPLIED else InputApplyOutcome.CLIPBOARD_UNCONFIRMED
            }
            assertEquals(expected, outcome)
            assertEquals(if (result == FocusedInputReplaceResult.ACTION_ACCEPTED) 1 else 0, reads)
        }
    }

    @Test fun stopDuringVerificationPropagatesWithoutOfferingAClipboardResult() = runTest {
        val cancel = CancellationException("user pressed cancel")
        try {
            inputReplacementOutcome(FocusedInputReplaceResult.ACTION_ACCEPTED) { throw cancel }
            fail("A cancelled request must finish immediately")
        } catch (caught: CancellationException) {
            assertSame(cancel, caught)
        }
    }
}
