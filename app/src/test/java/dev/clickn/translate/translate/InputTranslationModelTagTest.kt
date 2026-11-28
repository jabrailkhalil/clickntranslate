package dev.clickn.translate.translate

import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.TranslatorEngine
import org.junit.Assert.assertEquals
import org.junit.Test

class InputTranslationModelTagTest {
    @Test fun unsupportedOfflinePairsAreRejectedBeforeReplacingInput() {
        val settings = Settings(translatorEngine = TranslatorEngine.GOOGLE_ML_KIT, sourceLang = "ja", targetLang = "xx")
        assertEquals(InputTranslationPreparation.Rejected(InputTranslationPreparationError.UNSUPPORTED_ENGINE), InputTranslationPolicy.prepare("text", settings))
    }
}
