// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.download

import androidx.work.WorkInfo
import java.util.UUID
import org.junit.Assert.*
import org.junit.Test

class ModelDownloadCancelConfirmationTest {
    @Test fun onlyCompleteNotificationIdsCanIdentifyTheWorkToCancel() {
        val id = UUID.fromString("a73d90a9-16d3-4631-83e8-a84d2e9c5bc5")
        for (accepted in listOf(id.toString(), id.toString().uppercase())) {
            assertEquals(id, modelDownloadNotificationId(accepted))
        }
        for (invalid in listOf(null, "", "0-0-0-0-1", id.toString().replace('9', 'z'), " " + id)) {
            assertNull(modelDownloadNotificationId(invalid))
        }
    }

    @Test
    fun actions_tableDriven_onlyConfirmationCancelsTheSameRequestOnce() {
        data class Case(val action: String, val current: String?, val shouldCancel: Boolean)
        listOf(
            Case("confirm", "first", true),
            Case("cancel button", "first", false),
            Case("back", "first", false),
            Case("outside", "first", false),
            Case("confirm", null, false), // finished, failed, timeout or removed
            Case("confirm", "replacement", false),
        ).forEach { case ->
            val confirmation = ModelDownloadCancelConfirmation()
            assertNull(confirmation.request.value)
            assertFalse(confirmation.consume(case.current))
            confirmation.show("first")
            assertEquals("opening a dialog does not cancel", "first", confirmation.request.value)
            if (case.action != "confirm") confirmation.dismiss()
            assertEquals(case.toString(), case.shouldCancel, confirmation.consume(case.current))
            assertNull(confirmation.request.value)
            assertFalse("double confirm ignored", confirmation.consume(case.current))
        }
    }

    @Test
    fun keptWorkCanHaveADifferentIdOrAlreadyBeFinished() {
        val proposed = UUID.randomUUID()
        val retained = UUID.randomUUID()
        fun row(id: UUID, state: WorkInfo.State) = WorkInfo(id, state, setOf(ModelDownloadWorkPolicy.WORK_TAG))
        val completed = row(retained, WorkInfo.State.SUCCEEDED)
        assertEquals(retained, persistedModelWorkId(proposed, listOf(row(retained, WorkInfo.State.ENQUEUED))))
        assertEquals(retained, persistedModelWorkId(proposed, listOf(completed)))
        assertEquals(proposed, persistedModelWorkId(proposed, listOf(completed, row(proposed, WorkInfo.State.RUNNING))))
        assertTrue(runCatching { persistedModelWorkId(proposed, emptyList()) }.isFailure)
    }

    @Test
    fun workStates_tableDriven_onlyUnfinishedModelJobsAreCancellable() {
        assertFalse(canCancelModelDownload(null))
        WorkInfo.State.entries.forEach { state ->
            listOf(true, false).forEach { modelJob ->
                val tags = if (modelJob) setOf(ModelDownloadWorkPolicy.WORK_TAG) else setOf("gallery")
                val info = WorkInfo(UUID.randomUUID(), state, tags)
                assertEquals("$state model=$modelJob", modelJob && !state.isFinished, canCancelModelDownload(info))
            }
        }
    }
}
