package dev.clickn.translate.service

import dev.clickn.translate.translate.BatchTranslationUpdate
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.test.runTest
import org.junit.Assert.*
import org.junit.Test

class CaptureBatchDeliveryTest {
    @Test fun duplicatesAreBoundedAndFinalOnlyFillsUnreportedRows() = runTest {
        val results = mutableListOf<Pair<Int, String?>>()
        lateinit var late: (BatchTranslationUpdate) -> Unit
        assertTrue(deliverCaptureBatch(4, { update ->
            late = update
            repeat(5000) { update(BatchTranslationUpdate(2, "live")) }
            update(BatchTranslationUpdate(-1, "bad"))
            update(BatchTranslationUpdate(8, "bad"))
            listOf("zero", "one", "late retry")
        }, { row, _ -> results += row.index to row.text }, { _, _ -> fail() }))
        late(BatchTranslationUpdate(3, "too late"))
        assertEquals(listOf(2 to "live", 0 to "zero", 1 to "one", 3 to null), results)
    }

    @Test fun callbackResultsArrivingBeforeProviderErrorAreDeliveredBeforeTheMissingRows() = runTest {
        val published = mutableListOf<Int>()
        val error = IllegalArgumentException("network")
        assertFalse(deliverCaptureBatch(3, { publish ->
            publish(BatchTranslationUpdate(1, "ready"))
            throw error
        }, { row, _ -> published += row.index }, { missing, reason ->
            assertEquals(listOf(1), published)
            assertEquals(listOf(0,2), missing)
            assertSame(error, reason)
        }))
    }

    @Test fun cancellationDropsTheQueueAndPropagates() = runTest {
        val stopped = CancellationException("stop")
        try {
            deliverCaptureBatch(2, { send -> send(BatchTranslationUpdate(0, "early")); throw stopped },
                { _, _ -> fail("cancelled callback") }, { _, _ -> fail("cancelled work must not be failed") })
            fail()
        } catch (actual: CancellationException) { assertEquals(stopped.message, actual.message)
            assertTrue("original cancellation must remain in the cause chain",
                generateSequence<Throwable>(actual) { it.cause }.any { it === stopped }) }
    }
}
