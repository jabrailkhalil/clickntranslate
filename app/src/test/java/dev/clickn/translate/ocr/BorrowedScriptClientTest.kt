package dev.clickn.translate.ocr

import kotlinx.coroutines.*
import org.junit.Assert.*
import org.junit.Test

class BorrowedScriptClientTest {
    @Test fun closingUnusedClientDoesNotInitializeTheSdkAndFutureWorkCanReopenIt() = runBlocking {
        val closed = mutableListOf<Int>()
        var made = 0
        val provider = BorrowedScriptClient<Int>({ closed.add(it) }, { ++made })
        provider.close()
        assertEquals(0, made)
        val active = CompletableDeferred<Unit>()
        val release = CompletableDeferred<Unit>()
        val pending = async(start = CoroutineStart.UNDISPATCHED) {
            provider.withClient { active.complete(Unit); release.await(); it }
        }
        active.await()
        provider.close(); provider.close()
        assertTrue(closed.isEmpty())
        assertEquals(2, provider.withClient { it })
        release.complete(Unit)
        assertEquals(1, pending.await())
        assertEquals(listOf(1), closed)
        provider.close()
        assertEquals(listOf(1, 2), closed)
    }
    @Test fun nestedImageDerivativesCloseOnceAcrossCropScaleAndFailure() {
        val input = Any()
        val crop = Any()
        val scaled = Any()
        val closed = mutableListOf<Any>()
        try {
            withOcrDerivative(input, { crop }, closed::add) { cut ->
                withOcrDerivative(cut, { scaled }, closed::add) { size ->
                    withOcrDerivative(size, { it }, closed::add) { throw IllegalStateException("cancel") }
                }
            }
        } catch (_: IllegalStateException) { }
        org.junit.Assert.assertEquals(listOf(scaled, crop), closed)
        closed.clear()
        try {
            withOcrDerivative(input, { crop }, closed::add) { cut ->
                withOcrDerivative<Any, Unit>(cut, { throw IllegalStateException("allocation") }, closed::add) { }
            }
        } catch (_: IllegalStateException) { }
        org.junit.Assert.assertEquals(listOf(crop), closed)
    }
}
