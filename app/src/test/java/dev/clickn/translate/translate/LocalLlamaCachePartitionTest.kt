package dev.clickn.translate.translate

import dev.clickn.translate.data.Settings
import dev.clickn.translate.llm.LlmModelKind
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertNull
import org.junit.Test

class LocalLlamaCachePartitionTest {
    private val cache = TranslationCache()

    private fun key(system: String?, user: String, modelFile: String? = null): String =
        LocalLlamaTranslationCacheKey.build(
            cache, "same source", LlmModelKind.SAKURA_1_5B_Q4, "JA", "ZH-cn", 64, system, user, modelFile,
        )

    @Test
    fun instructionsContainingTheUserDelimiterKeepTheirOwnEntries() {
        val first = key("a|user=b", "c")
        val second = key("a", "b|user=c")
        assertNotEquals(first, second)
        cache.put(first, "first model answer", Settings())
        assertNull(cache.get(second, Settings()))
        assertEquals(key(null, "text"), key("", "text"))
    }

    @Test
    fun aReplacementAndAnUninstalledModelCannotServeThePreviousTranslation() {
        val before = key("prompt", "input", "device/101/4096/123")
        cache.put(before, "previous model answer", Settings())
        assertEquals("previous model answer", cache.get(key("prompt", "input", "device/101/4096/123"), Settings()))
        assertNull(cache.get(key("prompt", "input", "device/999/4096/123"), Settings()))
        assertNull(cache.get(key("prompt", "input"), Settings()))
    }
}
