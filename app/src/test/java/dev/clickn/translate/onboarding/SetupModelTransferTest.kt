package dev.clickn.translate.onboarding

import dev.clickn.translate.translate.MlKitDownloadPhase
import dev.clickn.translate.translate.MlKitModelDownloadState
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.cancelAndJoin
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class SetupModelTransferTest {
    @Test fun theModelPickerOnlyUsesResultsForTheCurrentPair() {
        val current = "en" to "ar"
        val missing = MlKitDownloadState.Missing(setOf("ar"))
        for (phase in MlKitDownloadPhase.entries) {
            val stale = MlKitModelDownloadState("en" to "de", phase, requestId = 5)
            assertEquals(phase.name, missing, stale.onboardingState(current, missing))
        }
        val loading = MlKitModelDownloadState(current, MlKitDownloadPhase.DOWNLOADING, requestId = 6)
        assertEquals(MlKitDownloadState.Downloading(6), loading.onboardingState(current, missing))
        assertEquals(missing, loading.copy(phase = MlKitDownloadPhase.CANCELLED).onboardingState(current, missing))
        val timeout = loading.copy(phase = MlKitDownloadPhase.TIMED_OUT)
        assertEquals(timeout, (timeout.onboardingState(current, missing) as MlKitDownloadState.Error).download)
        assertEquals(MlKitDownloadState.Ready, loading.copy(phase = MlKitDownloadPhase.READY).onboardingState(current, missing))
    }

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
