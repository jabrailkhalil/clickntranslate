package dev.clickn.translate.download

import androidx.work.WorkInfo
import androidx.work.workDataOf
import java.util.UUID
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.test.runTest
import org.junit.Assert.*
import org.junit.Test

class ModelQueueObservationTest {
    private fun row(id: UUID, state: WorkInfo.State, live: String = "", final: String = "", error: String = "") =
        WorkInfo(id, state, setOf(ModelDownloadWorkPolicy.WORK_TAG), progress = workDataOf(ModelDownloadWorker.KEY_STATUS to live),
            outputData = workDataOf(ModelDownloadWorker.KEY_STATUS to final, ModelDownloadWorker.KEY_ERROR to error))

    @Test fun aFastAdoptedJobIsIdentifiedWithOldFinishedRowsInUnknownOrder() {
        val old = UUID.randomUUID(); val actual = UUID.randomUUID(); val mine = UUID.randomUUID()
        val rows = listOf(row(actual, WorkInfo.State.SUCCEEDED), row(old, WorkInfo.State.FAILED))
        for (snapshot in listOf(rows, rows.reversed())) {
            assertEquals(actual, persistedModelWorkId(mine, snapshot, setOf(old)))
            assertThrows(IllegalStateException::class.java) { persistedModelWorkId(mine, snapshot, setOf(old, actual)) }
        }
    }

    @Test fun duplicatesAreSuppressedAndTerminalOutputExplainsFailure() = runTest {
        val id = UUID.randomUUID()
        val live = row(id, WorkInfo.State.RUNNING, "receiving")
        val shown = mutableListOf<String>()
        awaitModelDownload(flowOf(row(id, WorkInfo.State.ENQUEUED), live, live,
            row(id, WorkInfo.State.SUCCEEDED, "stale", "done")), shown::add)
        assertEquals(listOf("receiving", "done"), shown)
        try { awaitModelDownload(flowOf(row(id, WorkInfo.State.FAILED, "stale", "failed", "disk full"))) {}; fail() }
        catch (e: IllegalStateException) { assertEquals("disk full", e.message) }
        try { awaitModelDownload(flowOf(null)) {}; fail() }
        catch (e: IllegalStateException) { assertTrue(e.message!!.contains("queue")) }
    }

    @Test fun cancellationStopsAllWaitersAndDoesNotBecomeAModelFailure() = runTest {
        val stopped = CancellationException("caller")
        val visited = mutableListOf<Int>(); val left = mutableListOf<Int>()
        try {
            runModelDownloadsIndependently(listOf(1,2,3)) { index ->
                visited += index
                try { if (index == 2) { yield(); throw stopped }; awaitCancellation() }
                finally { left += index }
            }
            fail()
        } catch (actual: CancellationException) { assertEquals(stopped.message, actual.message)
            assertTrue("original cancellation must remain in the cause chain",
                generateSequence<Throwable>(actual) { it.cause }.any { it === stopped }) }
        assertEquals(visited.toSet(), left.toSet())
    }
}
