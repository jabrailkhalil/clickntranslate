package dev.clickn.translate.ui

import org.junit.Assert.*
import org.junit.Test

class EditorSettingsSearchTest {
    private fun score(label: String, query: String): Int? =
        SettingsSearchFields(label, "", emptyList(), emptyList()).let { fields ->
            SettingsSearchQuery.parse(query)?.let { fields.score(it, null) }
        }

    @Test fun optionalVowelsAccentsAndJoinersDoNotHideSettingsButOtherScriptsKeepMeaningfulMarks() {
        assertEquals(1000, score("Fréquence", "frequence"))
        assertEquals(1000, score("RÉSEAU", "réseau"))
        assertEquals(1000, score("العَـرَبِيَّة", "العربية"))
        assertEquals(1000, score("किताब", "किताब"))
        assertNull(score("किताब", "कतब"))
        assertNull(SettingsSearchQuery.parse("!#$ ·"))
        assertEquals(1000, score("проверяй", "проверяй"))
        assertNull(score("проверяй", "проверяи"))
    }

    @Test fun cachedLabelsRetainTheOriginalOrderOfRelevanceAndLiveValues() {
        val fields = SettingsSearchFields("Model size", "Language tools", listOf("Arabic", "Gulf"), listOf("XL", "Mini"))
        fun hit(text: String, value: String = "XL Turbo") = fields.score(SettingsSearchQuery.parse(text)!!, value)
        assertEquals(1000, hit("Model size"))
        assertEquals(900, hit("Mod"))
        assertEquals(800, hit("size model"))
        assertEquals(700, hit("xl turbo"))
        assertEquals(650, hit("turbo"))
        assertEquals(550, hit("mini"))
        assertEquals(400, hit("gulf"))
        assertEquals(200, hit("language"))
        assertEquals(100, hit("size gulf mini language"))
        assertNull(hit("empty language"))
        assertNull(hit("turbo", "other"))
    }
}