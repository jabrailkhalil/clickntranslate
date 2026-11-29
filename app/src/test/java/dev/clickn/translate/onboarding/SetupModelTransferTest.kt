package dev.clickn.translate.onboarding

import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.cancelAndJoin
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class SetupModelTransferTest {
    @Test fun aSlowInventoryCannotUndoACompletedTransferOrReopenItsProgress() = runBlocking {
        val model = SetupModelTransfer<Int>()
        val oldRead = CompletableDeferred<Int>()
        val firstRefresh = launch(start = CoroutineStart.UNDISPATCHED) { model.refresh { oldRead.await() } }
        val finish = CompletableDeferred<Unit>()
        lateinit var notify: (String) -> Unit
        val firstDownload = launch(start = CoroutineStart.UNDISPATCHED) {
            model.download({ 2 }) { callback ->
                notify = callback
                callback("downloading")
                finish.await()
            }
        }
        model.download({ error("unexpected rescan") }) { error("duplicate download") }
        model.refresh { error("rescan during download") }
        assertEquals("downloading", model.progress)
        finish.complete(Unit)
        firstDownload.join()
        notify("late worker callback")
        oldRead.complete(1)
        firstRefresh.join()
        assertNull(model.progress)
        assertNull(model.error)
        assertEquals(2, model.inventory)
    }

    @Test fun cancellationAndFailureLeaveInventoryUsableAndPermitRetry() = runBlocking {
        val model = SetupModelTransfer<String>()
        model.refresh { "cached" }
        val transfer = launch(start = CoroutineStart.UNDISPATCHED) {
            model.download({ error("cancelled") }) { CompletableDeferred<Unit>().await() }
        }
        transfer.cancelAndJoin()
        assertNull(model.progress)
        model.download({ error("disk read failed") }) { error("connection lost") }
        assertEquals("cached", model.inventory)
        assertEquals("connection lost", model.error)
        model.download({ "installed" }) { it("complete") }
        assertEquals("installed", model.inventory)
        assertNull(model.error)
    }
}
