package dev.clickn.translate.data

import java.util.Locale
import org.junit.Assert.*
import org.junit.Test

class DefaultScriptLocaleTest {
    @Test fun requestedScriptTakesPriorityOverRegion() {
        assertEquals("zh-CN", defaultTranslationTarget(Locale.forLanguageTag("zh-Hans-HK")))
        assertEquals("zh-TW", defaultTranslationTarget(Locale.forLanguageTag("zh-Hant-CN")))
        assertEquals("zh-TW", defaultTranslationTarget(Locale.forLanguageTag("zh-HK")))
        assertEquals(Languages.ZH_TW, Languages.byCode(" zh_tw "))
    }
}
