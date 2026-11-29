package dev.clickn.translate.ui

import dev.clickn.translate.R
import kotlinx.coroutines.*
import org.junit.Assert.*
import org.junit.Test

class SettingsSearchRuntimeTest {
    @Test fun preciseControlWinsOverLateParentAndPendingNavigationIsCancellable() = runBlocking {
        val owners = SettingsSearchAnchors<String>()
        val exact = setOf(9)
        val panel = setOf(9, 8, 7)
        owners.register(exact, "row")
        owners.register(panel, "card")
        assertEquals("row", owners.await(9))
        owners.unregister(exact, "row")
        assertEquals("card", owners.await(9))
        owners.unregister(panel, "card")
        val waiting = async(start = CoroutineStart.UNDISPATCHED) { owners.await(9, 1000) }
        val abandoned = async(start = CoroutineStart.UNDISPATCHED) { owners.await(5, 1000) }
        abandoned.cancelAndJoin()
        owners.register(exact, "replacement")
        assertEquals("replacement", waiting.await())
        assertTrue(abandoned.isCancelled)
        assertNull(owners.await(84, 1))
    }

    @Test fun unavailableProviderFieldsLeadDirectlyToEngineSelection() {
        val claude = checkNotNull(settingsSearchRoute(R.string.settings_search_item_anthropic_api_key))
        assertEquals(claude.itemLabelRes, claude.visibleTarget(dev.clickn.translate.data.TranslatorEngine.ANTHROPIC))
        assertEquals(R.string.settings_search_item_translator_engine, claude.visibleTarget(dev.clickn.translate.data.TranslatorEngine.OPENAI))
        val ocr = checkNotNull(settingsSearchRoute(R.string.settings_search_item_invert))
        assertEquals(ocr.itemLabelRes, ocr.visibleTarget(dev.clickn.translate.data.TranslatorEngine.OPENAI))
        assertEquals(SettingsSearchArea.PROMPTS, settingsSearchRoute(R.string.settings_search_item_prompt)!!.area)
    }

    @Test fun labelOrderMatchesOriginalStableSortIncludingEqualTitlesAndDynamicValuePriority() {
        val rows = settingsSearchCatalogEntries().take(50)
        val dictionary = rows.mapIndexed { i, entry -> entry.itemLabelRes to if (i % 3 == 0) "API" else "Label " + i }.toMap()
        val localize: (Int) -> String = { dictionary[it] ?: "group" }
        val index = LocalizedSettingsSearch(rows, localize)
        val values = mapOf(rows[4].itemLabelRes to "text priority", rows[5].itemLabelRes to "API")
        val folded = values.mapValues { it.value.lowercase() }
        for (word in listOf("api", "group", "text priority", "label", " ", "翻译", "äpi")) {
            val original = rows.mapNotNull { e ->
                settingsSearchScore(word, localize(e.itemLabelRes), localize(e.sectionLabelRes), e.keywords,
                    e.optionLabelResIds.map(localize), values[e.itemLabelRes])?.let { Triple(e, localize(e.itemLabelRes), it) }
            }.sortedWith(compareByDescending<Triple<SearchEntry,String,Int>> { it.third }.thenBy { it.second })
            for (count in listOf(0, 1, 20, 200)) {
                assertEquals(word, original.take(count).map { it.first }, index.results(word, folded, count))
            }
        }
    }
}
