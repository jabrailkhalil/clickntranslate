package dev.clickn.translate.service

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.test.runTest
import org.junit.Assert.*
import org.junit.Test

class CaptureTranslationReadTest {
    @Test fun onlineSnapshotsAreEmittedInOrderAndFinalIsTheLastCompleteSnapshot() = runTest {
        val presented = mutableListOf<String>()
        val actual = readCaptureTranslation(true, { error("No duplicate network request") },
            { flowOf("a", "abc", "abcdef") }, presented::add)
        assertEquals(listOf("a", "abc", "abcdef"), presented)
        assertEquals(CaptureTranslationRead("abcdef"), actual)
    }

    @Test fun interruptedStreamNeverPromotesAnIncompletePreviewToFinalText() = runTest {
        val failure = IllegalStateException("network")
        val presented = mutableListOf<String>()
        val actual = readCaptureTranslation(true, { fail(); null }, { flow { emit("a"); throw failure } }, presented::add)
        assertEquals(listOf("a"), presented)
        assertNull(actual.output)
        assertSame(failure, actual.failure)
    }

    @Test fun downstreamUiFailureAndUpstreamCancellationRemainVisibleToTheOwner() = runTest {
        val draw = IllegalStateException("window closed")
        try {
            readCaptureTranslation(true, { error("inactive") }, { flowOf("a") }) { throw draw }
            fail()
        } catch (expected: IllegalStateException) { assertSame(draw, expected) }
        for (streaming in listOf(false, true)) {
            val cancel = CancellationException("stop")
            try {
                readCaptureTranslation(streaming, { throw cancel }, { flow { throw cancel } }, { fail() })
                fail()
            } catch (expected: CancellationException) { assertSame(cancel, expected) }
        }
    }

    @Test fun nonStreamingProducesOneResultWithoutOpeningAStreamOrPublishingAPreview() = runTest {
        val actual = readCaptureTranslation(false, { "final" }, { error("unexpected stream") }) { fail() }
        assertEquals(CaptureTranslationRead("final"), actual)
        val failed = IllegalArgumentException("rejected")
        assertSame(failed, readCaptureTranslation(false, { throw failed }, { error("unused") }) {}.failure)
        assertSame(failed, readCaptureTranslation(true, { error("unused") }, { throw failed }) {}.failure)
    }
}
