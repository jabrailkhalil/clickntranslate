package dev.clickn.translate.ocr

import dev.clickn.translate.data.AutoOcrRoutingPolicy
import dev.clickn.translate.data.AutoOcrSettings
import dev.clickn.translate.data.BaiduOcrEndpoint
import dev.clickn.translate.data.BaiduOcrLanguage
import dev.clickn.translate.data.OcrEngineKind
import dev.clickn.translate.data.OcrEngineKind.*
import dev.clickn.translate.data.PaddleModelVersion
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.TencentOcrEndpoint
import dev.clickn.translate.data.TencentOcrLanguage
import java.util.Locale

object OcrLanguageCapability {
    private fun codes(tags: String) = tags.split(' ').toSet()
    private val mlLatin = codes("ca cs cy da de en es et fi fr ga hr hu id is it lt lv ms nb nl no pl pt ro sk sl sv tr vi")
    private val simplifiedAndTraditional = setOf("zh-CN", "zh-TW")
    private val mlAuto = mlLatin + simplifiedAndTraditional + setOf("ja", "ko")
    private val arabicEnglish = setOf("ar", "en")
    private val v5Cjk = simplifiedAndTraditional + setOf("en", "ja")
    private val v6Tiny = simplifiedAndTraditional +
        codes("af az bs ca cs cy da de en es et eu fi fr ga gl hr hu id is it ku la lb lt lv mi ms mt nl no oc pl pt qu rm ro sk sl sq sr sv sw tl tr uz vi")
    private val v6Full = v6Tiny + "ja"
    private val supported = mapOf(
        ML_KIT_AUTO to mlAuto, ML_KIT_LATIN to mlLatin, ML_KIT_JAPANESE to setOf("ja"),
        ML_KIT_KOREAN to setOf("ko"), ML_KIT_CHINESE to simplifiedAndTraditional,
        MANGA_OCR_JA to setOf("ja"), TESSERACT_ARABIC to arabicEnglish, PADDLE_AI_STUDIO to v6Full,
        YOUDAO to (simplifiedAndTraditional + codes("de en es fr it ja ko pt ru")),
        UMI_OCR to (simplifiedAndTraditional + codes("en ja ko ru")),
    )
    private val fixedScript = setOf(ML_KIT_LATIN, ML_KIT_CHINESE, ML_KIT_JAPANESE, ML_KIT_KOREAN, MANGA_OCR_JA)
    private val baiduByTag = BaiduOcrLanguage.entries.filter { it.bcp47 != null }.groupBy { it.bcp47 }
        .mapValues { it.value.first() }
    private val tencentByTag = TencentOcrLanguage.entries.filter { it.bcp47 != null }.groupBy { it.bcp47 }
        .mapValues { it.value.first() }
    private val baiduGeneric = setOf(BaiduOcrLanguage.AUTO_DETECT, BaiduOcrLanguage.CHN_ENG)
    private val tencentAuto = setOf(TencentOcrLanguage.AUTO, TencentOcrLanguage.MIX)
    private val tencentGeneric = tencentAuto + setOf(TencentOcrLanguage.ZH, TencentOcrLanguage.ZH_RARE)

    private fun code(input: String): String {
        val tag = input.trim().replace('_','-').lowercase(Locale.ROOT)
        val base = tag.substringBefore('-')
        if (base != "zh") return base
        val parts = tag.split('-')
        return if (parts.any { it == "hant" || it == "cht" || it == "tw" || it == "hk" || it == "mo" }) "zh-TW" else "zh-CN"
    }

    data class Recommendation(val engine: OcrEngineKind, val baiduEndpoint: BaiduOcrEndpoint? = null,
                              val baiduLanguage: BaiduOcrLanguage? = null, val tencentEndpoint: TencentOcrEndpoint? = null,
                              val tencentLanguage: TencentOcrLanguage? = null, val keysMissing: Boolean = false)

    fun supports(settings: Settings, sourceCode: String): Boolean {
        val lang = code(sourceCode)
        if (settings.ocrEngine == ML_KIT_AUTO) {
            if (lang.isEmpty() || lang == "auto") return true
            val route = settings.autoOcr.routeFor(lang) ?: return false
            return AutoOcrRoutingPolicy.supports(settings, lang, route)
        }
        return supports(settings.ocrEngine, lang, settings.baiduOcrEndpoint, settings.tencentOcrEndpoint,
            settings.baiduOcrLanguage, settings.tencentOcrLanguage, settings.paddleModelVersion)
    }

    fun supports(engine: OcrEngineKind, sourceCode: String, baiduEndpoint: BaiduOcrEndpoint = BaiduOcrEndpoint.GENERAL,
                 tencentEndpoint: TencentOcrEndpoint = TencentOcrEndpoint.GENERAL_BASIC,
                 baiduLanguage: BaiduOcrLanguage = BaiduOcrLanguage.CHN_ENG,
                 tencentLanguage: TencentOcrLanguage = TencentOcrLanguage.AUTO,
                 paddleModelVersion: PaddleModelVersion = PaddleModelVersion.V5_MOBILE): Boolean {
        val tag = code(sourceCode)
        // Use the same aliases as automatic OCR (nb/no and in/id), keeping both Chinese scripts.
        val lang = if ((engine == PADDLE_ONNX || engine == PADDLE_AI_STUDIO) && tag !in simplifiedAndTraditional) {
            AutoOcrSettings.languageKey(tag)
        } else tag
        if (lang.isEmpty()) return true
        val auto = lang == "auto"
        val chineseEnglish = lang == "en" || lang in simplifiedAndTraditional
        return when (engine) {
            BAIDU -> when {
                !baiduEndpoint.acceptsLanguageType -> auto || chineseEnglish
                auto -> baiduLanguage in baiduGeneric
                baiduLanguage.bcp47 == lang -> true
                baiduLanguage == BaiduOcrLanguage.AUTO_DETECT -> baiduByTag[lang]?.supportedOn(baiduEndpoint) == true
                else -> baiduLanguage == BaiduOcrLanguage.CHN_ENG && chineseEnglish
            }
            TENCENT -> when {
                !tencentEndpoint.acceptsLanguageType -> auto || chineseEnglish
                auto -> tencentLanguage in tencentAuto
                tencentLanguage.bcp47 == lang -> true
                tencentLanguage in tencentAuto -> chineseEnglish || tencentByTag[lang]?.supportedOn(tencentEndpoint) == true
                else -> tencentLanguage in tencentGeneric && chineseEnglish
            }
            PADDLE_ONNX -> auto || lang in when (paddleModelVersion) {
                PaddleModelVersion.V5_MOBILE -> v5Cjk
                PaddleModelVersion.V5_KOREAN -> supported.getValue(ML_KIT_KOREAN)
                PaddleModelVersion.V5_ARABIC -> arabicEnglish
                PaddleModelVersion.V6_TINY -> v6Tiny
                PaddleModelVersion.V6_SMALL, PaddleModelVersion.V6_MEDIUM -> v6Full
            }
            LUNA_OCR -> true
            else -> if (auto) engine !in fixedScript else supported[engine]?.contains(lang) == true
        }
    }

    fun recommendFor(sourceCode: String, current: Settings) = recommendFor(sourceCode, current.ocrEngine,
        current.baiduOcrEndpoint, current.tencentOcrEndpoint,
        current.baiduOcrApiKey.isNotBlank() && current.baiduOcrSecretKey.isNotBlank(),
        current.tencentSecretId.isNotBlank() && current.tencentSecretKey.isNotBlank())

    fun recommendFor(sourceCode: String, currentEngine: OcrEngineKind = ML_KIT_AUTO,
                     currentBaiduEndpoint: BaiduOcrEndpoint = BaiduOcrEndpoint.GENERAL,
                     currentTencentEndpoint: TencentOcrEndpoint = TencentOcrEndpoint.GENERAL_BASIC,
                     hasBaiduKey: Boolean = false, hasTencentKey: Boolean = false): Recommendation? {
        val lang = code(sourceCode)
        if (lang.isEmpty()) return null
        if (lang == "auto") return when (currentEngine) {
            BAIDU -> if (hasBaiduKey) Recommendation(BAIDU, currentBaiduEndpoint.takeIf { it.acceptsLanguageType }
                ?: BaiduOcrEndpoint.ACCURATE_BASIC, BaiduOcrLanguage.AUTO_DETECT) else Recommendation(ML_KIT_AUTO)
            TENCENT -> when {
                !hasTencentKey -> Recommendation(ML_KIT_AUTO)
                currentTencentEndpoint.acceptsLanguageType -> Recommendation(TENCENT, tencentEndpoint = TencentOcrEndpoint.GENERAL_BASIC,
                    tencentLanguage = TencentOcrLanguage.AUTO)
                else -> null
            }
            in fixedScript -> Recommendation(ML_KIT_AUTO)
            else -> null
        }

        val baidu = baiduByTag[lang]?.let { language ->
            val endpoint = when {
                currentEngine == BAIDU && hasBaiduKey && language.supportedOn(currentBaiduEndpoint) -> currentBaiduEndpoint
                language.supportedOn(BaiduOcrEndpoint.ACCURATE_BASIC) -> BaiduOcrEndpoint.ACCURATE_BASIC
                else -> BaiduOcrEndpoint.GENERAL_BASIC
            }
            Recommendation(BAIDU, endpoint, language, keysMissing = !hasBaiduKey)
        }
        val tencent = tencentByTag[lang]?.let { Recommendation(TENCENT, tencentEndpoint = TencentOcrEndpoint.GENERAL_BASIC,
            tencentLanguage = it, keysMissing = !hasTencentKey) }
        val local = when (lang) {
            "ar" -> TESSERACT_ARABIC
            "ja" -> if (currentEngine == MANGA_OCR_JA) MANGA_OCR_JA else ML_KIT_JAPANESE
            "ko" -> ML_KIT_KOREAN
            in simplifiedAndTraditional -> ML_KIT_CHINESE
            in mlLatin -> ML_KIT_LATIN
            else -> null
        }
        val configured = when (currentEngine) { BAIDU -> baidu; TENCENT -> tencent; else -> null }
        return configured?.takeUnless { it.keysMissing } ?: local?.let(::Recommendation)
            ?: baidu?.takeUnless { it.keysMissing } ?: tencent?.takeUnless { it.keysMissing } ?: baidu ?: tencent
    }

    fun betterOcrLanguageFor(sourceCode: String, engine: OcrEngineKind,
                             baiduEndpoint: BaiduOcrEndpoint, baiduLanguage: BaiduOcrLanguage,
                             tencentEndpoint: TencentOcrEndpoint, tencentLanguage: TencentOcrLanguage): Recommendation? {
        val lang = code(sourceCode)
        if (lang.isBlank() || lang == "auto") return null
        return when (engine) {
            BAIDU -> baiduByTag[lang]?.takeIf { baiduEndpoint.acceptsLanguageType && baiduLanguage in baiduGeneric &&
                baiduLanguage.bcp47 != lang && it.supportedOn(baiduEndpoint) }?.let { Recommendation(BAIDU, baiduEndpoint, it) }
            TENCENT -> tencentByTag[lang]?.takeIf { tencentEndpoint.acceptsLanguageType && tencentLanguage in tencentGeneric &&
                tencentLanguage.bcp47 != lang && it.supportedOn(tencentEndpoint) }?.let {
                    Recommendation(TENCENT, tencentEndpoint = tencentEndpoint, tencentLanguage = it)
                }
            else -> null
        }
    }

    fun inferSourceFor(engine: OcrEngineKind, baiduLanguage: BaiduOcrLanguage, tencentLanguage: TencentOcrLanguage) = when (engine) {
        BAIDU -> baiduLanguage.bcp47
        TENCENT -> tencentLanguage.bcp47
        ML_KIT_CHINESE -> "zh-CN"
        ML_KIT_JAPANESE, MANGA_OCR_JA -> "ja"
        ML_KIT_KOREAN -> "ko"
        else -> null
    }
}

val BaiduOcrEndpoint.acceptsLanguageType get() = this != BaiduOcrEndpoint.WEBIMAGE
val TencentOcrEndpoint.acceptsLanguageType get() = this == TencentOcrEndpoint.GENERAL_BASIC
