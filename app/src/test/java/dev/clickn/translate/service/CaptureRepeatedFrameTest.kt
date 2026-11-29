package dev.clickn.translate.service

import dev.clickn.translate.capture.*
import dev.clickn.translate.data.Settings
import kotlinx.coroutines.*
import org.junit.Assert.*
import org.junit.Test

class CaptureRepeatedFrameTest {
    private val options = Settings().copy(sourceLang = "en", targetLang = "ru", loopSkipSimilarFrames = true,
        loopTextStableDurationMs = 500)
    private fun frame(context: Int, hash: Long = 71) =
        LoopFrameFingerprint(70, 100, context, hash, byteArrayOf(17, 45, 42, 19))

    @Test fun theSamePixelsAreSkippedOnlyForTheSameProcessingContext() {
        val first = frame(options.hashCode())
        val previous = LoopFrameStabilityState(previous = first, lastProcessedExactHash = first.exactHash)
        fun verdict(next: LoopFrameFingerprint, settings: Settings = options) =
            decideCaptureFrame(next, first, previous, settings, false, true, false, 2000).change.decision
        assertEquals(LoopFramePreOcrDecision.SKIP_EXACT_FRAME, verdict(first))
        val changedLanguage = options.copy(targetLang = "ar")
        assertEquals(LoopFramePreOcrDecision.PROCESS, verdict(frame(changedLanguage.hashCode()), changedLanguage))
        val changedArea = options.copy(captureRegion = CaptureRegion(20, 40, 90, 140))
        assertEquals(LoopFramePreOcrDecision.PROCESS, verdict(frame(changedArea.hashCode()), changedArea))
        assertEquals(LoopFramePreOcrDecision.PROCESS, verdict(first, options.copy(loopSkipSimilarFrames = false)))
    }

    @Test fun stableTimeAndFullPageFallbackKeepTheOriginalProbeCadence() {
        val first = frame(1)
        val waiting = decideCaptureFrame(first, null, LoopFrameStabilityState(), options, true, false, false, 1000)
        assertTrue(waiting.waiting)
        val early = decideCaptureFrame(first, null, waiting.state, options, true, false, false, 1400)
        assertTrue(early.waiting)
        val ready = decideCaptureFrame(first, null, early.state, options, true, false, false, 1500)
        assertFalse(ready.waiting)
        assertEquals(LoopFrameStabilityDecision.PROCESS, ready.stability)
        val recorded = LoopFrameStabilityPolicy.markProcessed(ready.state, first, "translated")
        val repeated = decideCaptureFrame(first, first, recorded, options, true, false, false, 2000)
        assertTrue(repeated.waiting)
        val resumed = decideCaptureFrame(frame(1, 84), first, recorded, options, true, true, true, 2010)
        assertTrue(resumed.fullPageFallback)
        assertFalse(resumed.waiting)
        assertEquals(LoopFrameStabilityDecision.PROBE_TEXT_STABILITY, resumed.stability)
    }

    @Test fun aLateUncooperativeProviderCannotWriteIntoTheNextFrame() = runBlocking {
        for (reason in listOf("region", "language", "ownFocus", "stop", "newerBatch", "jobCancellation")) {
            val ui = CaptureUiVisibility()
            val geometry = CaptureGeometryBarrier()
            val gate = TranslationBatchGate(ui)
            val initial = geometry.snapshot()
            assertTrue(geometry.bindBatch(1, initial))
            gate.activate(1)
            val ready = CompletableDeferred<Unit>()
            var written = 0
            val obsolete = launch(start = CoroutineStart.UNDISPATCHED) {
                withContext(NonCancellable) { ready.await() }
                inCurrentCaptureFrame(geometry, gate, 1) { written++ }
            }
            when (reason) {
                "ownFocus" -> {
                    val activity = Any()
                    ui.started(activity)
                    ui.stopped(activity)
                }
                "newerBatch" -> {
                    geometry.bindBatch(2, initial)
                    gate.activate(2)
                }
                "jobCancellation" -> obsolete.cancel()
                else -> geometry.retire { gate.invalidate() }
            }
            ready.complete(Unit)
            obsolete.join()
            assertTrue(reason, obsolete.isCancelled)
            assertEquals(reason, 0, written)
            assertTrue(geometry.bindBatch(3, geometry.snapshot()))
            gate.activate(3)
            inCurrentCaptureFrame(geometry, gate, 3) { written = 3 }
            assertEquals(reason, 3, written)
        }
    }
    @Test fun aQueuedClearFromAnotherPageNeverErasesTheAlreadyPresentedResult() = runBlocking {
        val geometry = CaptureGeometryBarrier()
        val gate = TranslationBatchGate(CaptureUiVisibility())
        fun activate(id: Long) {
            assertTrue(geometry.bindBatch(id, geometry.snapshot()))
            gate.activate(id)
        }
        var visible: String? = "first"
        val pending = CompletableDeferred<Unit>()
        activate(1)
        val lateClear = launch(start = CoroutineStart.UNDISPATCHED) {
            pending.await()
            inCurrentCaptureFrame(geometry, gate, 1) { visible = null }
        }
        activate(2)
        inCurrentCaptureFrame(geometry, gate, 2) { visible = "second" }
        pending.complete(Unit)
        lateClear.join()
        assertTrue(lateClear.isCancelled)
        assertEquals("second", visible)
        inCurrentCaptureFrame(geometry, gate, 2) { visible = null }
        assertNull(visible)
    }
}
