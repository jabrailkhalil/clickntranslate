package dev.clickn.translate.data

import dev.clickn.translate.ocr.OcrLanguageCapability
import java.util.Locale
import kotlinx.serialization.Serializable

@Serializable
data class AutoOcrRoute(val engine: OcrEngineKind, val paddleVersion: PaddleModelVersion = PaddleModelVersion.V6_SMALL)

@Serializable
data class AutoOcrSettings(
    val routes: Map<String, AutoOcrRoute> = emptyMap(),
    val additionalLanguages: List<String> = emptyList(),
) {
    fun normalized(): AutoOcrSettings {
        val overrides = sortedMapOf<String, AutoOcrRoute>()
        for ((tag, instruction) in routes) {
            if (instruction.engine != OcrEngineKind.ML_KIT_AUTO) {
                usableLanguage(tag)?.let { overrides[it] = instruction }
            }
        }
        val extra = additionalLanguages.mapNotNullTo(sortedSetOf(), ::usableLanguage)
        return AutoOcrSettings(overrides, extra.toList())
    }

    fun routeFor(language: String, arabicPaddleReady: Boolean = false): AutoOcrRoute? {
        val tag = languageKey(language)
        return routes[tag] ?: defaultRoute(tag, arabicPaddleReady)
    }

    companion object {
        private val aliases = mapOf("nb" to "no", "in" to "id", "iw" to "he")
        private val direct = mapOf(
            "ar" to AutoOcrRoute(OcrEngineKind.TESSERACT_ARABIC),
            "ja" to AutoOcrRoute(OcrEngineKind.ML_KIT_JAPANESE),
            "ko" to AutoOcrRoute(OcrEngineKind.ML_KIT_KOREAN),
            "zh" to AutoOcrRoute(OcrEngineKind.ML_KIT_CHINESE),
        )
        private val latin = AutoOcrRoute(OcrEngineKind.ML_KIT_LATIN)
        private val paddle = AutoOcrRoute(OcrEngineKind.PADDLE_ONNX)
        internal val arabicPaddle = AutoOcrRoute(OcrEngineKind.PADDLE_ONNX, PaddleModelVersion.V5_ARABIC)

        fun languageKey(code: String): String {
            val cleaned = code.trim()
            val end = cleaned.indexOfAny(charArrayOf('-', '_')).takeIf { it >= 0 } ?: cleaned.length
            val base = cleaned.substring(0, end).lowercase(Locale.ROOT)
            return aliases[base] ?: base
        }

        private fun usableLanguage(code: String): String? =
            languageKey(code).takeUnless { it.isEmpty() || it == "auto" || it == "und" }

        fun defaultRoute(language: String, arabicPaddleReady: Boolean = false): AutoOcrRoute? {
            val tag = usableLanguage(language) ?: return null
            if (arabicPaddleReady && tag == "ar") return arabicPaddle
            return direct[tag]
                ?: latin.takeIf { OcrLanguageCapability.supports(it.engine, tag) }
                ?: paddle.takeIf { OcrLanguageCapability.supports(it.engine, tag, paddleModelVersion = it.paddleVersion) }
        }
    }
}

object AutoOcrRoutingPolicy {
    val candidates = OcrEngineCatalog.automaticRoutes()

    private val baidu = BaiduOcrLanguage.entries.filter { it.bcp47 != null }.groupBy { it.bcp47 }
    private val tencent = TencentOcrLanguage.entries.filter { it.bcp47 != null }
        .groupBy { AutoOcrSettings.languageKey(requireNotNull(it.bcp47)) }

    private fun Settings.baiduLanguage(tag: String): BaiduOcrLanguage =
        if (tag == "zh") BaiduOcrLanguage.CHN_ENG else baidu[tag]?.firstOrNull { it.supportedOn(baiduOcrEndpoint) } ?: baiduOcrLanguage

    private fun Settings.tencentLanguage(tag: String): TencentOcrLanguage =
        if (tag == "en" || tag == "zh") TencentOcrLanguage.AUTO else tencent[tag]?.firstOrNull { it.supportedOn(tencentOcrEndpoint) } ?: tencentOcrLanguage

    private fun AutoOcrRoute.sourceTag(tag: String) = if (engine == OcrEngineKind.TENCENT && tag == "no") "nb" else tag
    private fun AutoOcrRoute.model() = if (engine == OcrEngineKind.MANGA_OCR_JA) PaddleModelVersion.V6_SMALL else paddleVersion

    fun settingsFor(settings: Settings, language: String, route: AutoOcrRoute): Settings {
        val tag = AutoOcrSettings.languageKey(language)
        return settings.copy(ocrEngine = route.engine, paddleModelVersion = route.model(), sourceLang = route.sourceTag(tag),
            baiduOcrLanguage = settings.baiduLanguage(tag), tencentOcrLanguage = settings.tencentLanguage(tag))
    }

    fun supports(settings: Settings, language: String, route: AutoOcrRoute): Boolean {
        if (route.engine == OcrEngineKind.ML_KIT_AUTO) return false
        val tag = AutoOcrSettings.languageKey(language)
        return OcrLanguageCapability.supports(route.engine, route.sourceTag(tag),
            baiduEndpoint = settings.baiduOcrEndpoint, tencentEndpoint = settings.tencentOcrEndpoint,
            baiduLanguage = settings.baiduLanguage(tag), tencentLanguage = settings.tencentLanguage(tag),
            paddleModelVersion = route.model())
    }

    fun options(settings: Settings, language: String): List<AutoOcrRoute> = candidates.filter { supports(settings, language, it) }

    private val configurationChecks: Map<OcrEngineKind, (Settings) -> Boolean> = mapOf(
        OcrEngineKind.ML_KIT_AUTO to { false },
        OcrEngineKind.YOUDAO to { it.youdaoAppKey.isNotBlank() && it.youdaoAppSecret.isNotBlank() },
        OcrEngineKind.TENCENT to { it.tencentSecretId.isNotBlank() && it.tencentSecretKey.isNotBlank() },
        OcrEngineKind.BAIDU to { it.baiduOcrApiKey.isNotBlank() && it.baiduOcrSecretKey.isNotBlank() },
        OcrEngineKind.PADDLE_AI_STUDIO to { it.paddleAiStudioToken.isNotBlank() },
        OcrEngineKind.LUNA_OCR to { it.lunaOcrBaseUrl.isNotBlank() },
        OcrEngineKind.UMI_OCR to { it.umiOcrBaseUrl.isNotBlank() },
    )
    fun configured(settings: Settings, route: AutoOcrRoute): Boolean = configurationChecks[route.engine]?.invoke(settings) ?: true

    fun resolve(settings: Settings, language: String, ready: (AutoOcrRoute) -> Boolean): AutoOcrRoute? {
        val tag = AutoOcrSettings.languageKey(language)
        val requested = settings.autoOcr.routes[tag]?.takeIf { configured(settings, it) && supports(settings, tag, it) }
        if (requested != null && ready(requested)) return requested
        val preferred = AutoOcrSettings.arabicPaddle
        if (tag == "ar" && preferred != requested && ready(preferred)) return preferred
        val fallback = AutoOcrSettings.defaultRoute(tag) ?: return null
        return fallback.takeIf { it != requested && ready(it) }
    }
}
