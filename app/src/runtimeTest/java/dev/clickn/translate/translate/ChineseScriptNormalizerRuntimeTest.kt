package dev.clickn.translate.translate

import android.icu.text.Transliterator
import org.junit.Assert.assertEquals
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35])
class ChineseScriptNormalizerRuntimeTest {
    @Test fun regionalTermsAndContextualIcuConversionWorkInTheSameSentence() {
        val source = "皇后剪短了头发，软件已启动。"
        val context = Transliterator.getInstance("Simplified-Traditional").transliterate("皇后剪短了头发，")
        assertEquals(
            context + "軟體已啟動。",
            ChineseScriptNormalizer.normalizeForTarget(source, "zh-TW"),
        )
        assertEquals(
            source,
            ChineseScriptNormalizer.normalizeForTarget(context + "軟體已啟動。", "zh-CN"),
        )
    }
}
