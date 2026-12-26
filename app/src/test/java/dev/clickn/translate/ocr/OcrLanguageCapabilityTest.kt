// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.ocr

import dev.clickn.translate.data.AutoOcrRoute
import dev.clickn.translate.data.AutoOcrRoutingPolicy
import dev.clickn.translate.data.Languages
import dev.clickn.translate.data.OcrEngineKind
import dev.clickn.translate.data.PaddleModelVersion
import dev.clickn.translate.data.Settings
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class OcrLanguageCapabilityTest {

    @Test fun directPaddleAndAutomaticRoutesAgreeOnPickerTagsAndAndroidAliases() {
        val bokmal = Languages.byCode("nb").code
        assertTrue(bokmal == "nb")
        val engines = listOf(
            AutoOcrRoute(OcrEngineKind.PADDLE_ONNX, PaddleModelVersion.V6_TINY),
            AutoOcrRoute(OcrEngineKind.PADDLE_ONNX, PaddleModelVersion.V6_SMALL),
            AutoOcrRoute(OcrEngineKind.PADDLE_ONNX, PaddleModelVersion.V6_MEDIUM),
            AutoOcrRoute(OcrEngineKind.PADDLE_AI_STUDIO),
        )
        for (route in engines) {
            val settings = Settings(ocrEngine = route.engine, paddleModelVersion = route.paddleVersion)
            for (tag in listOf(bokmal, "nb-NO", "NO", "id-ID", "in_ID", "zh-Hant")) {
                assertTrue("$route should be an option for $tag", AutoOcrRoutingPolicy.supports(settings, tag, route))
                assertTrue("$route should accept $tag when selected directly", OcrLanguageCapability.supports(settings, tag))
            }
        }
        for (tag in listOf("nb", "no", "in", "id")) {
            assertFalse(OcrLanguageCapability.supports(OcrEngineKind.PADDLE_ONNX, tag,
                paddleModelVersion = PaddleModelVersion.V5_MOBILE))
        }
    }

    @Test
    fun paddleOnnxModelVersion_tableDriven_matchesOfficialLanguageCoverage() {
        data class Case(
            val name: String,
            val version: PaddleModelVersion,
            val languageCode: String,
            val expected: Boolean,
        )

        val cases = listOf(
            Case("v5 supports Japanese", PaddleModelVersion.V5_MOBILE, "ja", true),
            Case("v5 does not bundle French", PaddleModelVersion.V5_MOBILE, "fr", false),
            Case("Korean v5 supports Korean locale", PaddleModelVersion.V5_KOREAN, "ko-KR", true),
            Case("Korean v5 recommends a Latin OCR for English pages", PaddleModelVersion.V5_KOREAN, "en", false),
            Case("Korean v5 does not bundle Japanese", PaddleModelVersion.V5_KOREAN, "ja", false),
            Case("Korean v5 does not bundle Chinese", PaddleModelVersion.V5_KOREAN, "zh-CN", false),
            Case("Arabic v5 supports Arabic locale", PaddleModelVersion.V5_ARABIC, "ar-SA", true),
            Case("Arabic v5 supports mixed English", PaddleModelVersion.V5_ARABIC, "en", true),
            Case("Arabic v5 does not advertise Cyrillic", PaddleModelVersion.V5_ARABIC, "ru", false),
            Case("v6 tiny omits Japanese", PaddleModelVersion.V6_TINY, "ja", false),
            Case("v6 tiny supports French", PaddleModelVersion.V6_TINY, "fr", true),
            Case("v6 tiny supports Traditional Chinese", PaddleModelVersion.V6_TINY, "zh-TW", true),
            Case("v6 small supports Japanese", PaddleModelVersion.V6_SMALL, "ja", true),
            Case("v6 medium supports Quechua", PaddleModelVersion.V6_MEDIUM, "qu", true),
            Case("v6 models do not support Korean", PaddleModelVersion.V6_MEDIUM, "ko", false),
        )

        cases.forEach { case ->
            val supported = OcrLanguageCapability.supports(
                Settings(
                    ocrEngine = OcrEngineKind.PADDLE_ONNX,
                    paddleModelVersion = case.version,
                ),
                case.languageCode,
            )
            if (case.expected) {
                assertTrue(case.name, supported)
            } else {
                assertFalse(case.name, supported)
            }
        }
    }

    @Test
    fun paddleAiStudioPpOcrV6_supportsChineseJapaneseAndLatinButNotKorean() {
        data class Case(
            val languageCode: String,
            val expected: Boolean
        )

        val cases = listOf(
            Case("auto", true),
            Case("zh-CN", true),
            Case("zh-TW", true),
            Case("ja", true),
            Case("en", true),
            Case("fr", true),
            Case("de", true),
            Case("ko", false),
            Case("ar", false)
        )

        val settings = Settings(ocrEngine = OcrEngineKind.PADDLE_AI_STUDIO)
        cases.forEach { case ->
            val supported = OcrLanguageCapability.supports(settings, case.languageCode)
            if (case.expected) {
                assertTrue(case.languageCode, supported)
            } else {
                assertFalse(case.languageCode, supported)
            }
        }
    }
}
