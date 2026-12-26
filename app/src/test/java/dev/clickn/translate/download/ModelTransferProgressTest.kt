package dev.clickn.translate.download

import androidx.work.Data

import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.launch
import kotlinx.coroutines.test.runTest
import org.junit.Assert.*
import org.junit.Test

class ModelTransferProgressTest {
    @Test fun terminalErrorWithLongNonLatinDetailFitsWorkManagerWithoutSplittingEmoji() {
        assertEquals("HTTP 429", modelFailureDetail("HTTP 429"))
        for (message in listOf("错".repeat(2000), "ت".repeat(1022) + "📂".repeat(1000))) {
            val detail = modelFailureDetail(message)
            assertTrue(detail.endsWith("…"))
            assertTrue(message.startsWith(detail.dropLast(1)))
            assertEquals(detail, detail.toByteArray().decodeToString())
            val terminal = Data.Builder()
                .putString(ModelDownloadWorker.KEY_STATUS, "下载失败：$detail")
                .putString(ModelDownloadWorker.KEY_ERROR, detail)
                .putString(ModelDownloadWorker.KEY_FILE, "model.onnx")
                .putStringArray(ModelDownloadWorker.KEY_SPECS, arrayOf(ModelDownloadSpec.mangaOcr().encode()))
                .putLong(ModelDownloadWorker.KEY_FINISHED_AT, 123L)
                .build()
            assertEquals(detail, terminal.getString(ModelDownloadWorker.KEY_ERROR))
        }
    }

    @Test fun throttlePreservesExactLastBytesFileBoundariesMirrorRestartAndTerminalModel() = runTest {
        val progress = ModelTransferProgress()
        val a = ModelTransferFrame(ModelDownloadSpec.mangaOcr(), 1, 2, "a.onnx", 20, 100)
        val sent = mutableListOf<ModelTransferFrame>()
        suspend fun add(state: ModelTransferFrame, time: Long) = progress.offer(state, time, false) { sent += it }
        add(a, 100); add(a.copy(downloaded = 21), 102); add(a.copy(downloaded = 24), 103)
        assertEquals(24L, progress.current.downloaded)
        assertEquals(listOf(a), sent)
        val restarted = a.copy(downloaded = 0)
        add(restarted, 104)
        val second = a.copy(file = "b.onnx", downloaded = 0, total = -1)
        add(second, 105)
        val measured = second.copy(total = 300)
        add(measured, 106)
        val next = measured.copy(index = 2)
        add(next, 107); add(a.copy(downloaded = 5), 108)
        val terminal = next.copy(active = false)
        add(terminal, 109); add(next.copy(downloaded = 40), 111)
        assertEquals(listOf(a, restarted, second, measured, next, terminal), sent)
        assertEquals(terminal, progress.current)
    }

    @Test fun concurrentPublisherCannotOverwriteATerminalRecordWhileThePreviousWorkManagerWriteIsSuspended() = runTest {
        val tracker = ModelTransferProgress()
        val first = ModelTransferFrame(index = 1, count = 1, file = "m", downloaded = 40, total = 120)
        val entered = CompletableDeferred<Unit>(); val release = CompletableDeferred<Unit>()
        val log = mutableListOf<String>()
        val slow = launch { tracker.offer(first, 0, true) {
            log += "write"; entered.complete(Unit); release.await(); log += "notification"
        } }
        entered.await()
        val end = launch { tracker.offer(first.copy(active = false), 10, true) { log += "terminal" } }
        testScheduler.runCurrent()
        assertEquals(listOf("write"), log)
        release.complete(Unit)
        slow.join(); end.join()
        assertEquals(listOf("write", "notification", "terminal"), log)
        assertFalse(tracker.current.active)
    }
}
