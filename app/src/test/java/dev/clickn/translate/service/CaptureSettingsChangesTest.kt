package dev.clickn.translate.service

import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.TranslatorEngine
import org.junit.Assert.*
import org.junit.Test

class CaptureSettingsChangesTest {
    @Test fun aDragDoesNotResetRecognitionAndTheFirstWindowPositionComesFromOneSnapshot() {
        val changes = CaptureSettingsChanges()
        val original = Settings().copy(floatingButtonX = 35, floatingButtonY = 71, sourceLang = "en")
        val first = changes.receive(original)
        assertTrue(first.initial)
        assertFalse(first.invalidatesCapture)
        assertFalse(first.retireLocalModel)
        val drag = changes.receive(original.copy(floatingButtonX = 184, floatingButtonY = 22))
        assertFalse(drag.initial)
        assertFalse(drag.invalidatesCapture)
        assertEquals(first.processing, drag.processing)
        val newLanguage = changes.receive(original.copy(sourceLang = "ar"))
        assertTrue(newLanguage.invalidatesCapture)
        assertEquals("ar", newLanguage.processing.sourceLang)
    }

    @Test fun onlyLeavingTheNativeModelFamilySchedulesAnIdleRelease() {
        val changes = CaptureSettingsChanges()
        fun set(engine: TranslatorEngine) = changes.receive(Settings().copy(translatorEngine = engine)).retireLocalModel
        assertFalse(set(TranslatorEngine.LOCAL_SAKURA))
        assertFalse(set(TranslatorEngine.LOCAL_HY_MT2))
        assertTrue(set(TranslatorEngine.LIBRETRANSLATE))
        assertFalse(set(TranslatorEngine.LIBRETRANSLATE))
        assertFalse(set(TranslatorEngine.LOCAL_HY_MT2))
    }
}
