package dev.clickn.translate.tts

import org.junit.Assert.*
import org.junit.Test

class TtsFailureCycleTest {
    @Test(timeout = 1500) fun mutualCausesAreReportedOnce() {
        val a = Exception("Voice unavailable")
        val b = Exception("Provider", a)
        a.initCause(b)
        assertEquals(TtsFailureUiReason.Generic("Voice unavailable"), ttsFailureUiReason(a))
    }
    @Test fun detailHasNoBrokenSurrogatesAndDoesNotCountTrailingWhitespace() {
        assertEquals("x".repeat(158) + "…", shortSpeechFailureDetail("x".repeat(158) + "🌍z"))
        assertEquals("x".repeat(160), shortSpeechFailureDetail("x".repeat(160) + "  "))
    }
}
