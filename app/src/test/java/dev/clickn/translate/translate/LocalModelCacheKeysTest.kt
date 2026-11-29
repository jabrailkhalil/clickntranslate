package dev.clickn.translate.translate

import dev.clickn.translate.llm.LlamaEngineLifecycleGate
import java.io.File
import java.nio.file.Files
import java.nio.file.StandardCopyOption
import java.security.MessageDigest
import kotlinx.coroutines.*
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

class LocalModelCacheKeysTest {
    @get:Rule val tmp = TemporaryFolder()

    @Test fun replacingGgufBeforeSessionAcquisitionKeepsTheAnswerWithTheLoadedFile() = runBlocking {
        val installed = tmp.newFile("translator.gguf").apply { writeText("weights-A") }
        fun identity(file: File) = MessageDigest.getInstance("SHA-256").digest(file.readBytes()).contentHashCode().toString()
        val gate = LlamaEngineLifecycleGate()
        val booked = CompletableDeferred<Unit>()
        val release = CompletableDeferred<Unit>()
        val busy = launch { gate.withSession { booked.complete(Unit); release.await() } }
        booked.await()
        val initialIdentity = identity(installed)
        val observed = CompletableDeferred<Unit>()
        val cache = mutableMapOf<String, String>()
        val task = async {
            val keys = LocalModelCacheKeys(identity(installed)) { src, prompt, model -> "$model|$src|$prompt" }
            val speculative = keys.initial("source", "prompt")
            observed.complete(Unit)
            gate.withSession {
                val actual = identity(installed)
                val key = keys.inSession("source", "prompt", speculative, actual)
                cache[key] = "translated with ${installed.readText()}"
            }
        }
        observed.await()
        val update = tmp.newFile("next.gguf").apply { writeText("weights-B") }
        Files.move(update.toPath(), installed.toPath(), StandardCopyOption.REPLACE_EXISTING)
        release.complete(Unit)
        task.await()
        busy.join()
        assertFalse(cache.containsKey("$initialIdentity|source|prompt"))
        assertEquals("translated with weights-B", cache["${identity(installed)}|source|prompt"])
    }

    @Test fun unchangedSessionReusesEveryPrecomputedKeyAcrossAnOcrBatch() {
        var calculations = 0
        val keys = LocalModelCacheKeys("A") { src, prompt, revision ->
            calculations++
            "$revision/$src/$prompt"
        }
        for (i in 1..60) {
            val source = i.toString()
            val prompt = "Translate $source"
            val key = keys.initial(source, prompt)
            assertSame(key, keys.inSession(source, prompt, key, "A"))
        }
        assertEquals(60, calculations)
    }
}
