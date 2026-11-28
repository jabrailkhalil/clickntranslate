package dev.clickn.translate.translate

import dev.clickn.translate.data.NiuTransMode
import org.junit.Assert.assertEquals
import org.junit.Test

class NiuTransScriptAliasTest {
    @Test
    fun explicitChineseScriptSurvivesRegionAndAndroidLocaleSeparators() {
        for (mode in NiuTransMode.entries) {
            assertEquals("cht", NiuTransLanguageCatalog.mapTarget("zh-Hant-TW", mode))
            assertEquals("cht", NiuTransLanguageCatalog.mapTarget("zh_Hant_HK", mode))
            assertEquals("zh", NiuTransLanguageCatalog.mapSource("zh-Hans-HK", mode))
            assertEquals("cht", NiuTransLanguageCatalog.mapTarget("zh-CHT", mode))
        }
    }
}
