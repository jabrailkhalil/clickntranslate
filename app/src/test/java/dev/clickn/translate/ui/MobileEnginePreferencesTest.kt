package dev.clickn.translate.ui

import dev.clickn.translate.data.OcrEngineCatalog
import dev.clickn.translate.data.OcrEngineGroup
import dev.clickn.translate.data.OcrEngineKind
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.TranslatorEngine
import org.junit.Assert.*
import org.junit.Test

class MobileEnginePreferencesTest {
    @Test fun allSupportedTranslatorsAppearOnceWithTheDefaultFirst() {
        val options = mobileTranslationOptions(localLlmSupported = true)
        assertEquals(TranslatorEngine.GOOGLE, options.first())
        assertEquals(TranslatorEngine.entries.toSet(), options.toSet())
        assertEquals(options.size, options.toSet().size)
        assertEquals(options - setOf(TranslatorEngine.LOCAL_HY_MT2, TranslatorEngine.LOCAL_SAKURA),
            mobileTranslationOptions(localLlmSupported = false))
    }

    @Test fun externalOcrAsksForConfigurationWhileOnDeviceChoicesDoNot() {
        for (option in OcrEngineCatalog.options) {
            assertEquals(option.engine.name, option.group != OcrEngineGroup.ON_DEVICE,
                ocrConnectionFields(option.engine).isNotEmpty())
        }
    }

    @Test fun ocrCredentialsAreDraftedAndOnlyThisConnectionIsApplied() {
        val original = Settings(translatorEngine = TranslatorEngine.GOOGLE)
        val edit = MobileOcrConnection(OcrEngineKind.BAIDU, original)
        edit.fields[ProviderSetting.BaiduOcrKey] = " sample-key "
        assertFalse(edit.ready(original))
        edit.fields[ProviderSetting.BaiduOcrSecret] = "sample-secret"
        assertTrue(edit.ready(original))
        assertEquals("", original.baiduOcrApiKey)
        val newer = original.copy(targetLang = "fr", translatorEngine = TranslatorEngine.ANTHROPIC, apiKey = "retained")
        assertEquals(newer.copy(ocrEngine = OcrEngineKind.BAIDU, baiduOcrApiKey = "sample-key",
            baiduOcrSecretKey = "sample-secret"), edit.applyTo(newer))
    }

    @Test fun localOcrRequiresAnAddressAcceptedByItsActualClient() {
        for ((engine, field) in listOf(OcrEngineKind.UMI_OCR to ProviderSetting.UmiUrl, OcrEngineKind.LUNA_OCR to ProviderSetting.LunaUrl)) {
            val current = Settings()
            val edit = MobileOcrConnection(engine, current)
            edit.fields[field] = "definitely not a URL"
            assertFalse(edit.ready(current))
            edit.fields[field] = "http://192.168.1.4:1224"
            assertTrue(edit.ready(current))
            assertEquals(engine, edit.applyTo(current).ocrEngine)
        }
    }
}
