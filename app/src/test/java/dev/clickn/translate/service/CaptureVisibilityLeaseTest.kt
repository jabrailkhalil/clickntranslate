package dev.clickn.translate.service

import kotlinx.coroutines.*
import kotlinx.coroutines.test.runTest
import org.junit.Assert.*
import org.junit.Test

class CaptureVisibilityLeaseTest {
    @Test fun cancellationAfterHidingAndBeforeOwnershipTransferRestoresExactlyTheAcquiredWindow() = runTest {
        val hidden = CompletableDeferred<Unit>()
        val a = Any()
        val restores = mutableListOf<Any>()
        val task = launch {
            captureVisibilityLease<Any>(restore = { yield(); restores += it }) { claim ->
                claim(a)
                hidden.complete(Unit)
                awaitCancellation()
            }
        }
        hidden.await()
        task.cancelAndJoin()
        assertEquals(listOf(a), restores)
    }

    @Test fun callerOwnsSuccessfulHandoffsAndAnExceptionBeforeAcquireHasNothingToRestore() = runTest {
        val a = Any()
        assertSame(a, captureVisibilityLease<Any>({ fail("already returned") }) { claim -> a.also(claim) })
        try {
            captureVisibilityLease<Any>({ fail("nothing hidden") }) { error("not acquired") }
            fail()
        } catch (e: IllegalStateException) { assertEquals("not acquired", e.message) }
    }
}
