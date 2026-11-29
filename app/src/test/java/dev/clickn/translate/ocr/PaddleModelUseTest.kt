package dev.clickn.translate.ocr

import kotlinx.coroutines.*
import org.junit.Assert.*
import org.junit.Test

class PaddleModelUseTest {
    @Test fun versionSwitchAndCloseWaitForBorrowersAndSameVersionCanRunConcurrently() = runBlocking {
        val events = mutableListOf<String>()
        val gate = PaddleModelUse<String> { events += "close" }
        val end = CompletableDeferred<Unit>()
        val old = async(start = CoroutineStart.UNDISPATCHED) {
            gate.run("ar", { events += "load:ar" }) { end.await(); events += "finish:ar" }
        }
        gate.run("ar", { error("already loaded") }) { events += "second:ar" }
        gate.close()
        val next = async(start = CoroutineStart.UNDISPATCHED) {
            gate.run("ja", { events += "load:ja" }) { events += "finish:ja" }
        }
        assertFalse(next.isCompleted)
        assertEquals(listOf("load:ar", "second:ar"), events)
        end.complete(Unit)
        old.await(); next.await()
        assertEquals(listOf("load:ar","second:ar","finish:ar","close","load:ja","finish:ja"),events)
    }

    @Test fun cancelledWaiterCannotReplaceActiveSessionAndFailedLoadCanBeRetried() = runBlocking {
        var loads = 0
        val gate = PaddleModelUse<String> {}
        val stop = CompletableDeferred<Unit>()
        val old = async(start = CoroutineStart.UNDISPATCHED) { gate.run("ar",{loads++}) { stop.await() } }
        val waiter = launch(start = CoroutineStart.UNDISPATCHED) { gate.run("ja",{ error("cancelled") }) {} }
        waiter.cancelAndJoin()
        stop.complete(Unit)
        old.await()
        gate.run("ar",{error("unnecessary reload")}){}
        assertThrows(IllegalStateException::class.java) { runBlocking { gate.run("ja",{error("broken")}){} } }
        gate.run("ja",{loads++}){}
        assertEquals(2,loads)
    }
}
