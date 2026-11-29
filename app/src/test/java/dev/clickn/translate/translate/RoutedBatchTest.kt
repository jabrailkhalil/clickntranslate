package dev.clickn.translate.translate

import org.junit.Assert.*
import org.junit.Test

class RoutedBatchTest {
    private val sources = listOf("one", "2", "three", "four")
    private val available = listOf("corrected", "2", null, null)

    @Test fun sharedPromptSeesThePageAndCannotOverrideLocalCorrections() {
        val messages = mutableListOf<BatchTranslationUpdate>()
        val plan = RoutedBatch(sources, available, true, messages::add)
        assertEquals(sources, plan.input)
        plan.deliverAvailable()
        plan.deliverBackend(BatchTranslationUpdate(0, "ignored"), String::uppercase)
        plan.deliverBackend(BatchTranslationUpdate(2, "answer", 10), String::uppercase)
        plan.deliverBackend(BatchTranslationUpdate(2, "duplicate"), String::uppercase)
        assertEquals(listOf("corrected", "2", "ANSWER", null), plan.finish(listOf("ignored", "ignored", "answer"), String::uppercase))
        assertEquals(listOf(0, 1, 2, 3), messages.map { it.index })
        assertEquals(10L, messages[2].elapsedMs)
    }

    @Test fun compactBatchesRestoreOriginalIndicesAndCompleteSilentRows() {
        val messages = mutableListOf<BatchTranslationUpdate>()
        val plan = RoutedBatch(sources, available, false, messages::add)
        assertEquals(listOf("three", "four"), plan.input)
        plan.deliverAvailable()
        plan.deliverBackend(BatchTranslationUpdate(-1, "out"), String::uppercase)
        plan.deliverBackend(BatchTranslationUpdate(1, "last"), String::uppercase)
        assertEquals(listOf("corrected", "2", "THIRD", "LAST"), plan.finish(listOf("third", "last"), String::uppercase))
        assertEquals(listOf(0, 1, 3, 2), messages.map { it.index })
        assertTrue(RoutedBatch(sources, sources, true, messages::add).input.isEmpty())
    }
}
