package dev.clickn.translate.translate

import dev.clickn.translate.data.Settings
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.emptyFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class DefaultBatchCancellationTest {
    @Test
    fun aCancelledProviderStopsTheBatchWithoutPublishingMissingRows() = runBlocking {
        val translator = object : Translator {
            override suspend fun translate(source: String, settings: Settings): String {
                if (source == "cancel") throw CancellationException("translation stopped")
                return source
            }

            override fun translateStream(source: String, settings: Settings) = emptyFlow<String>()
        }
        val updates = mutableListOf<BatchTranslationUpdate>()
        val error = runCatching {
            translator.translateBatchIncremental(listOf("cancel", "second"), Settings(), updates::add)
        }.exceptionOrNull()
        assertTrue(error is CancellationException)
        assertTrue(updates.isEmpty())
    }

    @Test
    fun aCancelledConsumerGetsNoAdditionalCallbacks() = runBlocking {
        val translator = BatchProvider(listOf("one", "two", "three"))
        val observed = mutableListOf<Int>()
        val request = launch {
            val ownJob = coroutineContext[Job]!!
            translator.translateBatchIncremental(listOf("a", "b", "c"), Settings()) {
                observed += it.index
                ownJob.cancel()
            }
        }
        request.join()
        assertEquals(listOf(0), observed)
    }

    @Test
    fun incompleteAndExtraProviderResultsStayWithinTheInputPositions() = runBlocking {
        for (rows in listOf(listOf("A"), listOf("A", "B", "C"))) {
            val updates = mutableListOf<BatchTranslationUpdate>()
            val result = BatchProvider(rows).translateBatchIncremental(listOf("a", "b"), Settings(), updates::add)
            assertEquals(listOf("A", rows.getOrNull(1)), result)
            assertEquals(result, updates.map { it.text })
            assertEquals(listOf(0, 1), updates.map { it.index })
        }
    }

    private class BatchProvider(private val rows: List<String?>) : Translator {
        override suspend fun translateBatch(sources: List<String>, settings: Settings) = rows
        override suspend fun translate(source: String, settings: Settings): String? = error("Batch only")
        override fun translateStream(source: String, settings: Settings) = emptyFlow<String>()
    }
}
