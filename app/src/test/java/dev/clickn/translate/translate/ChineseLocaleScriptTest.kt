package dev.clickn.translate.translate

import org.junit.Assert.assertEquals
import org.junit.Test

class ChineseLocaleScriptTest {
    @Test fun androidLocaleSpellingsRespectTheExplicitScript() {
        assertEquals(ChineseScriptNormalizer.TargetScript.TRADITIONAL, ChineseScriptNormalizer.targetScriptFor("zh_Hant_CN"))
        assertEquals(ChineseScriptNormalizer.TargetScript.SIMPLIFIED, ChineseScriptNormalizer.targetScriptFor("zh_Hans_TW"))
        assertEquals("繁體中文", ChineseScriptNormalizer.normalizeForTarget("繁体中文", "zh_TW"))
    }
}
