package dev.clickn.translate.llm

import dev.clickn.translate.data.LlmMirrorChoice
import dev.clickn.translate.data.Settings
import java.io.File
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.async
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeout
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

class LlmModelFileOperationsTest {
    @get:Rule val folder = TemporaryFolder()

    @Test
    fun deletingDuringTransferCannotRestoreTheOldFileOrEraseTheNextInstallation() = runBlocking {
        withTimeout(6000) {
            val file = File(folder.root, "fixture.gguf").apply { writeText("previous") }
            val entered = CompletableDeferred<Unit>()
            val finishRead = CompletableDeferred<Unit>()
            val first = async(Dispatchers.IO) {
                runCatching {
                    LlmModelFileOperations.transfer(file) {
                        entered.complete(Unit)
                        // A provider can still return bytes after receiving a cancellation request.
                        withContext(NonCancellable) { finishRead.await(); file.writeText("stale") }
                    }
                }
            }
            entered.await()
            assertTrue(LlmModelFileOperations.delete(file))
            assertFalse(file.exists())
            val next = async(Dispatchers.IO) {
                LlmModelFileOperations.transfer(file) { file.writeText("new") }
            }
            finishRead.complete(Unit)
            assertTrue(first.await().exceptionOrNull() is CancellationException)
            next.await()
            assertEquals("new", file.readText())
        }
        Unit
    }

    @Test
    fun deletingAResumableDownloadRemovesItsMatchingMetadataAndLeavesOtherModelsAlone() {
        val target = File(folder.root, "model.gguf").apply { writeText("installed") }
        val partial = File(target.path + ".tmp").apply { writeText("partial") }
        val metadata = File(partial.path + ".metadata").apply { writeText("transfer checkpoint") }
        val other = File(folder.root, "other.gguf.tmp.metadata").apply { writeText("keep") }
        assertTrue(LlmModelFileOperations.delete(target))
        assertFalse(target.exists())
        assertFalse(partial.exists())
        assertFalse(metadata.exists())
        assertEquals("keep", other.readText())
    }

    @Test
    fun mirrorsAppendTheFilenameToThePathAndPreserveTheQueryAndExplicitFileUrl() {
        val kind = LlmModelKind.SAKURA_1_5B_Q4
        val base = Settings(localLlmMirror = LlmMirrorChoice.CUSTOM)
        for (prefix in listOf("https://example.org/content/?ticket=one", "https://example.org/content/" + kind.fileName + "?ticket=one")) {
            val url = LlmModelInstaller.downloadLocation(kind, base.copy(localLlmMirrorUrl = prefix))
            assertEquals("/content/" + kind.fileName, url.encodedPath)
            assertEquals("one", url.queryParameter("ticket"))
        }
    }
}
