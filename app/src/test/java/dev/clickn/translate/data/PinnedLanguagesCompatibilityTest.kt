package dev.clickn.translate.data

import org.junit.Assert.assertEquals
import org.junit.Test

class PinnedLanguagesCompatibilityTest {
    @Test fun importsKeepFavoriteOrderAndAllowOneTapToRemoveLegacySpellings() {
        val legacy = listOf(" FR ", "zh_tw", "fr", "EN-us", "de", "", "ZH-TW")
        assertEquals(listOf("fr", "zh-TW", "en-US", "de"), normalizedPinnedLanguages(legacy))
        assertEquals(listOf("fr", "en-US", "de"), togglePinnedLanguage(legacy, "zh-TW"))
        assertEquals(listOf("fr", "zh-TW", "en-US", "de", "ja"), togglePinnedLanguage(legacy, "JA"))
        assertEquals(listOf("fr", "zh-TW", "en-US", "de"), togglePinnedLanguage(legacy, " "))
    }

    @Test fun ocrSpecificLanguageTagsStayDistinctFromRelatedTranslationLanguages() {
        val pins = listOf("en", "en-GB", "PT-br", "pt", "provider/OCR")
        assertEquals(listOf("en", "en-GB", "pt-BR", "pt", "provider/OCR"), normalizedPinnedLanguages(pins))
        assertEquals(listOf("en", "en-GB", "pt-BR", "pt"), togglePinnedLanguage(pins, "Provider/Ocr"))
        assertEquals(listOf("auto"), normalizedPinnedLanguages(listOf("AUTO", "auto")))
    }
}
