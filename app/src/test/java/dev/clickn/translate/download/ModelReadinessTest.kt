// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.download

import dev.clickn.translate.llm.LlmModelKind
import org.junit.Assert.assertEquals
import org.junit.Test
import kotlinx.coroutines.async

class ModelReadinessTest {
    @Test fun slowSdkResultCannotUndoANewerRefreshOrRemoval() = kotlinx.coroutines.runBlocking {
        val inventory = MlKitReadinessInventory()
        suspend fun delayedRefresh(interrupt: suspend () -> Unit) {
            val release = kotlinx.coroutines.CompletableDeferred<Unit>()
            val old = async(start = kotlinx.coroutines.CoroutineStart.UNDISPATCHED) {
                inventory.refresh { release.await(); setOf("es") }
            }
            interrupt()
            release.complete(Unit)
            old.await()
        }
        delayedRefresh { inventory.refresh { setOf("fr", "de") } }
        assertEquals(setOf("fr", "de"), inventory.installed)
        delayedRefresh { inventory.invalidate() }
        assertEquals(emptySet<String>(), inventory.installed)
    }
    @Test
    fun readinessStateAndDownloadPermission_areTableDriven() {
        data class Case(
            val name: String,
            val installed: Boolean,
            val supported: Boolean,
            val expectedState: ModelReadinessState,
            val expectedReady: Boolean,
            val expectedDownloadable: Boolean,
        )

        val cases = listOf(
            Case("missing supported", false, true, ModelReadinessState.MISSING, false, true),
            Case("installed supported", true, true, ModelReadinessState.READY, true, false),
            Case("missing unsupported", false, false, ModelReadinessState.UNSUPPORTED, false, false),
            Case("installed unsupported", true, false, ModelReadinessState.UNSUPPORTED, false, false),
        )

        cases.forEach { case ->
            val readiness = ModelReadiness(
                spec = ModelDownloadSpec.llm(LlmModelKind.SAKURA_1_5B_Q4),
                installed = case.installed,
                supported = case.supported,
                totalBytes = if (case.installed) 123L else 0L,
            )
            assertEquals(case.name, case.expectedState, readiness.state)
            assertEquals(case.name, case.expectedReady, readiness.ready)
            assertEquals(case.name, case.expectedDownloadable, readiness.downloadable)
        }
    }
}
