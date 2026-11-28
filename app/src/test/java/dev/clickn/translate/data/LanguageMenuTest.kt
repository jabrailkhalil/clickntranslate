package dev.clickn.translate.data

import java.io.File
import java.util.Locale
import javax.xml.parsers.DocumentBuilderFactory
import org.junit.Assert.assertEquals
import org.junit.Test
import org.w3c.dom.Element

class LanguageMenuTest {
    private val choices = listOf(
        LanguageChoice(Languages.byCode("es"), "Испанский", "español"),
        LanguageChoice(Languages.byCode("ru"), "Русский", "русский"),
        LanguageChoice(Languages.AUTO, "Определить язык", ""),
        LanguageChoice(Languages.byCode("en"), "Английский", "English"),
        LanguageChoice(Languages.byCode("de"), "Немецкий", "Deutsch"),
    )

    @Test fun russianPickerUsesDisplayedNamesAndPreservesAutomaticFirst() {
        val sorted = localizedLanguageOrder(choices, Locale.forLanguageTag("ru"))
        assertEquals(listOf("auto", "en", "es", "de", "ru"), sorted.map { it.code })
        assertEquals(listOf("en"), matchingLanguages(sorted, " english ").map { it.code })
        assertEquals(listOf("de"), matchingLanguages(sorted, "НЕМЕЦ").map { it.code })
        assertEquals("es", matchingLanguages(sorted, "ES").first().code)
    }

    @Test fun duplicateAndUnavailablePriorityCodesCannotIntroduceRows() {
        val available = choices.filter { it.language != Languages.AUTO }.map { it.language }
        val sorted = prioritizeLanguages(available, listOf("AUTO", "DE", "de", "zz", "es"))
        assertEquals(listOf("de", "es", "ru", "en"), sorted.map { it.code })
    }

    @Test fun languageCodesHaveTheirActualNamesInEveryInterfaceLanguage() {
        val keys = listOf("lang_en", "lang_ka", "lang_ja", "lang_sw", "lang_tr")
        val expected = mapOf(
            "values" to listOf("English", "Georgian", "Japanese", "Swahili", "Turkish"),
            "values-ru" to listOf("Английский", "Грузинский", "Японский", "Суахили", "Турецкий"),
            "values-fr" to listOf("Anglais", "Géorgien", "Japonais", "Swahili", "Turc"),
            "values-de" to listOf("Englisch", "Georgisch", "Japanisch", "Suaheli", "Türkisch"),
            "values-es" to listOf("Inglés", "Georgiano", "Japonés", "Suajili", "Turco"),
            "values-zh-rCN" to listOf("英语", "格鲁吉亚语", "日语", "斯瓦希里语", "土耳其语"),
        )
        val parser = DocumentBuilderFactory.newInstance().newDocumentBuilder()
        for ((directory, names) in expected) {
            val strings = parser.parse(File("src/main/res/$directory/strings.xml")).getElementsByTagName("string")
            val byKey = (0 until strings.length).map { strings.item(it) as Element }
                .associate { it.getAttribute("name") to it.textContent }
            assertEquals(directory, names, keys.map(byKey::getValue))
        }
    }
}
