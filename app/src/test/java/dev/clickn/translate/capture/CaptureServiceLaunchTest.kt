package dev.clickn.translate.capture

import org.junit.Assert.*
import org.junit.Test

class CaptureServiceLaunchTest {
    @Test fun acceptedRequestReturnsNormallyWithoutReportingFailure() {
        var requests = 0
        requireCaptureServiceStart({ requests++; true }) { fail("Unexpected failure: $it") }
        assertEquals(1, requests)
    }

    @Test fun rejectedStartReachesTheHostOnceAndDoesNotReplayConsent() {
        for (cause in listOf(SecurityException(), IllegalStateException())) {
            val errors = mutableListOf<Exception>()
            var requests = 0
            val thrown = assertThrows(Exception::class.java) {
                requireCaptureServiceStart({ requests++; throw cause }) { errors += it }
            }
            assertSame(cause, thrown)
            assertEquals(listOf(cause), errors)
            assertEquals(1, requests)
        }
    }

    @Test fun missingServiceIsReportedAndCannotBeMistakenForAnAcceptedStart() {
        val errors = mutableListOf<Exception>()
        val thrown = assertThrows(IllegalStateException::class.java) {
            requireCaptureServiceStart({ false }) { errors += it }
        }
        assertEquals(listOf(thrown), errors)
    }
}
