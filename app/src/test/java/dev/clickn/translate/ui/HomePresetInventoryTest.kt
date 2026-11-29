package dev.clickn.translate.ui

import dev.clickn.translate.data.OcrEngineKind
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.TranslatorEngine
import dev.clickn.translate.data.TranslationPresetCatalog
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Test

class HomePresetInventoryTest {
    @Test fun installedArabicOcrAndActualMlKitLanguagesUnlockEveryMatchingPreset() = runBlocking {
        val settings = Settings().copy(sourceLang = "ar", targetLang = "en", ocrEngine = OcrEngineKind.TESSERACT_ARABIC,
            translatorEngine = TranslatorEngine.GOOGLE_ML_KIT, textOrientationAutoDetect = false)
        val first = TranslationPresetCatalog.fromSettings("first","A","A",settings)
        val second = first.copy(id = "second")
        var arabicChecks = 0
        var languageChecks = 0
        suspend fun read(installed: Boolean) = inspectHomePresets(listOf(first,second), { error("no local LLM") },
            { error("no LLM") }, { error("no Paddle") }, { error("no manga") }, { error("no orientation") },
            { arabicChecks++; installed }, { languageChecks++; if (installed) setOf("ar") else emptySet() })
        assertTrue(read(true).values.all { it.isEmpty() })
        val missing = read(false)
        assertEquals(setOf(TranslationPresetModelIssueKind.TESSERACT_MISSING,TranslationPresetModelIssueKind.ML_KIT_MISSING),
            missing.getValue("first").map { it.kind }.toSet())
        assertEquals(2,arabicChecks)
        assertEquals(2,languageChecks)
    }
    @Test fun anEmptyCarouselDoesNotInitializeAnyEngine() = runBlocking {
        assertTrue(inspectHomePresets(emptyList(), { error("unneeded") }, { error("unneeded") },
            { error("unneeded") }, { error("unneeded") }, { error("unneeded") }, { error("unneeded") }, { error("unneeded") }).isEmpty())
    }
}
