package dev.clickn.translate.service

import kotlinx.coroutines.*
import kotlinx.coroutines.test.runTest
import org.junit.Assert.*
import org.junit.Test

class CaptureRowSchedulingTest {
    @Test fun manyRowsRunInParallelWithinAFixedLimitAndKeepTheirOriginalIndexes() = runTest {
        val gate = CompletableDeferred<Unit>()
        val starts = mutableListOf<Int>()
        val done = mutableListOf<Int>()
        var active = 0
        var peak = 0
        val job = launch {
            runCaptureRows(301, 4) { row ->
                starts += row
                peak = maxOf(peak, ++active)
                if (row < 4) gate.await()
                delay((row % 3).toLong())
                done += row
                active--
            }
        }
        testScheduler.runCurrent()
        assertEquals(listOf(0, 1, 2, 3), starts)
        gate.complete(Unit)
        job.join()
        assertEquals(4, peak)
        assertEquals((0..300).toList(), done.sorted())
        assertEquals(301, starts.size)
    }

    @Test fun cancellationInsideProviderStopsEveryWorkerAndDoesNotClaimRemainingRows() = runTest {
        val started = mutableListOf<Int>()
        val stopped = mutableListOf<Int>()
        val cause = CancellationException("Provider stopped")
        try {
            runCaptureRows(1000, 3) { row ->
                started += row
                try {
                    if (row == 1) { yield(); throw cause }
                    awaitCancellation()
                } finally { stopped += row }
            }
            fail()
        } catch (c: CancellationException) { assertEquals(cause.message, c.message)
            assertTrue("original cancellation must remain in the cause chain",
                generateSequence<Throwable>(c) { it.cause }.any { it === cause }) }
        assertEquals(started.toSet(), stopped.toSet())
        assertTrue(started.size <= 3)
        runCaptureRows(0) { fail("empty page") }
    }

    @Test fun completionOfAnOlderPageCannotIdleTheNewPageEvenForLargeIds() {
        val owner = CaptureLoopTranslationOwner()
        owner.start(5000) {}
        owner.start(5001) {}
        assertFalse(owner.finish(5000))
        assertTrue(owner.busy)
        try { owner.start(5000) { throw CancellationException() }; fail() } catch (_: CancellationException) {}
        assertTrue(owner.finish(5001))
        assertFalse(owner.busy)
        owner.start(5002) {}
        owner.reset()
        assertFalse(owner.finish(5002))
    }
}
