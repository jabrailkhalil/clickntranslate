package dev.clickn.translate.service

import dev.clickn.translate.R
import org.junit.Assert.*
import org.junit.Test

class OcrNoResultFeedbackTest {
    @Test fun manualRequestsAlwaysProvideTheActionableMessageEvenAfterAnotherFailure() {
        val notices = CaptureOcrNotices()
        val empty = requireNotNull(captureOcrIssue("", unreliable = false))
        val uncertain = requireNotNull(captureOcrIssue("Visible text", unreliable = true))
        assertEquals(R.string.ocr_no_text_help, empty.message)
        assertEquals(12_000L, empty.durationMs)
        assertEquals(R.string.toast_ocr_unreliable_result, uncertain.message)
        assertEquals(4_500L, uncertain.durationMs)
        repeat(3) { assertTrue(notices.publish(empty, automatic = false)) }
        assertTrue(notices.publish(uncertain, automatic = false))
    }

    @Test fun backgroundFramesCannotKeepTheSameHintOnScreenIndefinitely() {
        val notices = CaptureOcrNotices()
        assertTrue(notices.publish(CaptureOcrIssue.EMPTY, automatic = true))
        repeat(200) { assertFalse(notices.publish(CaptureOcrIssue.EMPTY, automatic = true)) }
        assertTrue(notices.publish(CaptureOcrIssue.UNRELIABLE, automatic = true))
        assertFalse(notices.publish(CaptureOcrIssue.UNRELIABLE, automatic = true))
        notices.reset()
        assertTrue(notices.publish(CaptureOcrIssue.UNRELIABLE, automatic = true))
        assertTrue(notices.publish(CaptureOcrIssue.UNRELIABLE, automatic = false))
    }

    @Test fun aRecognizerReturningOnlyWhitespaceHasTheSameOutcomeAsZeroBoxes() {
        assertEquals(CaptureOcrIssue.EMPTY, captureOcrIssue(" \n\t ", unreliable = true))
        assertEquals(CaptureOcrIssue.EMPTY, captureOcrIssue("", unreliable = false))
        assertNull(captureOcrIssue("مَلَك", unreliable = false))
        assertNull(captureOcrIssue("123", unreliable = false))
    }
}
