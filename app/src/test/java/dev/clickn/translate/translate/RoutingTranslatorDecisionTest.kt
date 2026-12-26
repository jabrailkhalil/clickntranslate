// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.translate

import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.TranslatorEngine
import org.junit.Assert.assertEquals
import org.junit.Test

class RoutingTranslatorDecisionTest {
    @Test
    fun unsupportedSakuraLanguagePairsCannotImplicitlySelectANetworkService() {
        val supported = listOf("ja" to "zh-CN", "ja-JP" to "zh-CN", " ja " to " zh-cn ")
        val unsupported = listOf("ja" to "ru", "zh-CN" to "ja", "en" to "zh-CN", "auto" to "zh-CN", "ja" to "zh-TW", "ja" to "en", "ja" to "auto")
        for (pair in supported + unsupported) {
            val settings = Settings(sourceLang = pair.first, targetLang = pair.second,
                translatorEngine = TranslatorEngine.LOCAL_SAKURA)
            assertEquals(pair.toString(), if (pair in supported) TranslatorEngine.LOCAL_SAKURA else null,
                RoutingTranslator.routedEngine(settings, deviceCapable = true))
            assertEquals(pair.toString(), TranslatorEngine.LOCAL_SAKURA,
                RoutingTranslator.routedEngine(settings, deviceCapable = false))
        }
    }

    @Test
    fun changingDeviceSupportNeverMovesHyMt2OnlineOrRewritesAnyOtherProvider() {
        for (engine in TranslatorEngine.entries - TranslatorEngine.LOCAL_SAKURA) {
            val settings = Settings(translatorEngine = engine, sourceLang = "en", targetLang = "ru")
            assertEquals(engine, RoutingTranslator.routedEngine(settings, deviceCapable = true))
            assertEquals(engine, RoutingTranslator.routedEngine(settings, deviceCapable = false))
        }
    }
}
