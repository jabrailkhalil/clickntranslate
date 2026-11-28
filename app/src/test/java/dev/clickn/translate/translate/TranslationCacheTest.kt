// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.translate

import dev.clickn.translate.data.Settings
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotEquals
import org.junit.Test

class TranslationCacheTest {
    @Test fun readsRefreshRecencyAndReplacingAnEntryDoesNotEvictAnotherOne() {
        val cache = TranslationCache(2)
        val settings = Settings()
        cache.put("a", "A", settings)
        cache.put("b", "B", settings)
        assertEquals("A", cache.get("a", settings))
        cache.put("c", "C", settings)
        cache.put("a", "new", settings)
        assertEquals(null, cache.get("b", settings))
        assertEquals("C", cache.get("c", settings))
        assertEquals("new", cache.get("a", settings))
    }

    @Test
    fun hashCollisionsCannotReturnAnotherSourceOrPromptTranslation() {
        assertEquals("Aa".hashCode(), "BB".hashCode())
        val cache = TranslationCache()
        val settings = Settings()
        val first = cache.key("Aa", "google", "ru", "Aa")
        val otherSource = cache.key("BB", "google", "ru", "Aa")
        val otherPrompt = cache.key("Aa", "google", "ru", "BB")
        cache.put(first, "only the first text", settings)
        assertNotEquals(first, otherSource)
        assertNotEquals(first, otherPrompt)
        assertEquals(null, cache.get(otherSource, settings))
        assertEquals(null, cache.get(otherPrompt, settings))
    }

    @Test
    fun cachePolicy_tableDriven() {
        data class Case(
            val name: String,
            val developerOptionsEnabled: Boolean,
            val disableTranslationCache: Boolean,
            val value: String,
            val expectedEnabled: Boolean,
            val expected: Boolean,
        )

        listOf(
            Case("normal mode valid translation", false, false, " translated ", true, true),
            Case("stored disable flag is inert when developer mode is off", false, true, "text", true, true),
            Case("developer mode with cache enabled", true, false, "text", true, true),
            Case("developer mode disables cache", true, true, "text", false, false),
            Case("empty", false, false, "", true, false),
            Case("space", false, false, "   ", true, false),
            Case("line breaks and tabs", false, false, "\n\t", true, false),
        ).forEach { case ->
            val settings = Settings(
                developerOptionsEnabled = case.developerOptionsEnabled,
                disableTranslationCache = case.disableTranslationCache,
            )
            assertEquals(
                "${case.name} enabled",
                case.expectedEnabled,
                TranslationCachePolicy.isEnabled(settings),
            )
            assertEquals(
                "${case.name} write",
                case.expected,
                TranslationCachePolicy.shouldCache(settings, case.value),
            )
        }
    }

    @Test
    fun remove_evictsOnlyTheRejectedEntry() {
        val settings = Settings()
        val cache = TranslationCache(capacity = 2)
        cache.put("rejected", "[Background Information] leaked", settings)
        cache.put("valid", "正常译文", settings)

        cache.remove("rejected")

        assertEquals(null, cache.get("rejected", settings))
        assertEquals("正常译文", cache.get("valid", settings))
    }
}
