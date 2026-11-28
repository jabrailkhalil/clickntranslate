package dev.clickn.translate.translate

import dev.clickn.translate.data.Settings
import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertSame
import org.junit.Test

class WordSelectDeliveryTest {
    private class Provider : Translator {
        var dictionaries = 0
        var primary = 0

        override suspend fun translateWord(source: String, settings: Settings): WordResult {
            dictionaries++
            return WordResult(definitions = listOf("definition"))
        }

        override suspend fun translate(source: String, settings: Settings): String {
            primary++
            return "translation"
        }

        override fun translateStream(source: String, settings: Settings) = flowOf("partial")
    }

    @Test
    fun aFailingDictionaryConsumerDoesNotStartAnotherTranslation() = runBlocking {
        val translator = Provider()
        val failure = IllegalStateException("word card closed")
        val stages = mutableListOf<WordSelectTranslationStage>()
        val result = runCatching {
            WordSelectTranslationCoordinator(translator).execute(
                "word", Settings(streamingTranslate = false), "word", {}, { throw failure }, stages::add,
            )
        }
        assertSame(failure, result.exceptionOrNull())
        assertEquals(1, translator.dictionaries)
        assertEquals(0, translator.primary)
        assertEquals(listOf(WordSelectTranslationStage.DICTIONARY_STARTED, WordSelectTranslationStage.DICTIONARY_FINISHED), stages)
    }

    @Test
    fun aBlankDictionaryTermUsesPrimaryTranslationAndClockAdjustmentsCannotReportNegativeLatency() = runBlocking {
        val provider = Provider()
        val ticks = listOf(1_000L, 980L).iterator()
        val outcome = WordSelectTranslationCoordinator(provider) { ticks.next() }.execute(
            "source", Settings(streamingTranslate = false), " \n ", {}, {},
        )
        assertEquals(0, provider.dictionaries)
        assertEquals("translation", outcome.translation)
        assertEquals(0L, outcome.firstChunkLatencyMs)
    }
}
