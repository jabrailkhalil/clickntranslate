package dev.clickn.translate.onboarding

import dev.clickn.translate.data.*
import dev.clickn.translate.ocr.OcrLanguageCapability
import dev.clickn.translate.translate.MlKitLanguagePolicy
import java.net.URI
import java.net.URISyntaxException
import java.util.Locale

enum class OnboardingStep {
    WELCOME, SOURCE_LANGUAGE, TARGET_LANGUAGE, DISPLAY_MODE, USAGE, MANGA_DIRECTION, TRANSLATION_METHOD,
    RECOMMENDED_MODELS_DOWNLOAD, OFFLINE_LANGUAGE_DOWNLOAD, MANGA_OFFLINE_DOWNLOAD, CLOUD_CONFIG, TTS, SUMMARY
}
enum class OnboardingUsage { DAILY, MANGA }
enum class OnboardingDisplayMode { ADAPTIVE_OVERLAY, BELOW_SOURCE, FLOATING_WINDOW }
enum class OnboardingMangaDirection { FOLLOW_RECOGNITION, HORIZONTAL_LEFT_TO_RIGHT, VERTICAL_RIGHT_TO_LEFT }
enum class OnboardingTranslationMethod { OFFLINE, CLOUD_LLM }
enum class OnboardingTtsChoice(val provider: TtsProvider?) {
    DISABLED(null), SYSTEM(TtsProvider.SYSTEM), GENERIC_HTTP(TtsProvider.GENERIC_HTTP), VOLCENGINE(TtsProvider.VOLCENGINE),
    MINIMAX(TtsProvider.MINIMAX), MIMO(TtsProvider.MIMO)
}
enum class CloudApiProtocol { OPENAI, ANTHROPIC }
enum class CloudApiRegion { MAINLAND_CHINA, INTERNATIONAL }
enum class CloudConfigError { BASE_URL_REQUIRED, BASE_URL_INVALID, API_KEY_REQUIRED, MODEL_REQUIRED }

enum class CloudProvider(
    val displayName: String, val baseUrl: String, val protocol: CloudApiProtocol = CloudApiProtocol.OPENAI,
    val internationalBaseUrl: String? = null, val sortName: String = displayName, internal val guide: String? = null,
) {
    DEEPSEEK("DeepSeek", "https://api.deepseek.com/v1/", guide = "https://api-docs.deepseek.com/"),
    KIMI("Kimi", "https://api.moonshot.cn/v1/", internationalBaseUrl = "https://api.moonshot.ai/v1/",
        guide = "https://platform.kimi.com/docs/get-api-key"),
    MINIMAX("MiniMax", "https://api.minimaxi.com/v1/", internationalBaseUrl = "https://api.minimax.io/v1/",
        guide = "https://platform.minimax.cn/docs/api-reference/api-overview"),
    GLM("GLM", "https://open.bigmodel.cn/api/paas/v4/", internationalBaseUrl = "https://api.z.ai/api/paas/v4/",
        guide = "https://docs.bigmodel.cn/cn/api/introduction"),
    MIMO("MiMo", "https://api.xiaomimimo.com/v1/", guide = "https://mimo.mi.com/docs/en-US/quick-start/faq/api-integration"),
    OPENAI("OpenAI", "https://api.openai.com/v1/", guide = "https://developers.openai.com/api/docs"),
    CLAUDE("Claude", "https://api.anthropic.com", protocol = CloudApiProtocol.ANTHROPIC, guide = "https://platform.claude.com/docs/en/intro"),
    GEMINI("Gemini", "https://generativelanguage.googleapis.com/v1beta/openai/", guide = "https://ai.google.dev/gemini-api/docs"),
    MODELSCOPE("魔搭 ModelScope", "https://api-inference.modelscope.cn/v1/", sortName = "ModelScope", guide = "https://modelscope.cn/docs"),
    OPENROUTER("OpenRouter", "https://openrouter.ai/api/v1/", guide = "https://openrouter.ai/docs/quickstart"),
    AIHUBMIX("AIHubMix", "https://aihubmix.com/v1/", guide = "https://docs.aihubmix.com/cn"),
    AI_302("302.AI", "https://api.302ai.cn/v1/", internationalBaseUrl = "https://api.302.ai/v1/", guide = "https://doc.302.ai/"),
    SCNET("国家超算互联网（SCNet）", "https://api.scnet.cn/api/llm/v1/", sortName = "SCNet",
        guide = "https://www.scnet.cn/ac/openapi/doc/2.0/moduleapi/overview.html"),
    CUSTOM("Custom", "");

    val supportsRegions get() = internationalBaseUrl != null
    fun baseUrlFor(region: CloudApiRegion): String? = internationalBaseUrl?.let {
        if (region == CloudApiRegion.INTERNATIONAL) it else baseUrl
    }
    companion object {
        val sortedChoices = entries.filterNot { it == CUSTOM }.sortedBy { it.sortName.lowercase(Locale.ROOT) } + CUSTOM
    }
}

data class OnboardingDraft(
    val sourceLang: String = "ja", val targetLang: String = "zh-CN",
    val displayMode: OnboardingDisplayMode = OnboardingDisplayMode.ADAPTIVE_OVERLAY,
    val usage: OnboardingUsage = OnboardingUsage.DAILY,
    val mangaDirection: OnboardingMangaDirection = OnboardingMangaDirection.FOLLOW_RECOGNITION,
    val translationMethod: OnboardingTranslationMethod = OnboardingTranslationMethod.OFFLINE,
    val cloudProvider: CloudProvider = CloudProvider.DEEPSEEK, val cloudBaseUrl: String = CloudProvider.DEEPSEEK.baseUrl,
    val cloudApiKey: String = "", val cloudModel: String = "", val ttsChoice: OnboardingTtsChoice = OnboardingTtsChoice.DISABLED,
) {
    override fun toString() = "OnboardingDraft(usage=$usage, display=$displayMode, method=$translationMethod, provider=$cloudProvider)"
}

object OnboardingPolicy {
    private val localTranslators = setOf(TranslatorEngine.GOOGLE_ML_KIT, TranslatorEngine.LOCAL_SAKURA, TranslatorEngine.LOCAL_HY_MT2)

    private fun baseLanguage(tag: String) = tag.trim().replace('_', '-').substringBefore('-').lowercase(Locale.ROOT)
    fun isMlKitPairSupported(sourceLang: String, targetLang: String) =
        MlKitLanguagePolicy.isSupportedLanguageTag(sourceLang) && MlKitLanguagePolicy.isSupportedLanguageTag(targetLang)
    fun isSakuraPairSupported(sourceLang: String, targetLang: String) = sourceLang == "ja" && targetLang == "zh-CN"

    fun usesJapaneseMangaOcr(draft: OnboardingDraft) =
        draft.usage == OnboardingUsage.MANGA && isSakuraPairSupported(draft.sourceLang, draft.targetLang)
    fun usesSakuraMangaTranslation(draft: OnboardingDraft) =
        usesJapaneseMangaOcr(draft) && draft.translationMethod == OnboardingTranslationMethod.OFFLINE
    fun usesHyMt2MangaTranslation(draft: OnboardingDraft) =
        draft.translationMethod == OnboardingTranslationMethod.OFFLINE && draft.usage == OnboardingUsage.MANGA && !usesJapaneseMangaOcr(draft)

    fun offlineTranslatorEngine(draft: OnboardingDraft, localLlmSupported: Boolean): TranslatorEngine {
        if (draft.usage != OnboardingUsage.MANGA || !localLlmSupported) return TranslatorEngine.GOOGLE_ML_KIT
        return if (usesSakuraMangaTranslation(draft)) TranslatorEngine.LOCAL_SAKURA else TranslatorEngine.LOCAL_HY_MT2
    }

    fun canUseOfflineTranslation(draft: OnboardingDraft, localLlmSupported: Boolean) =
        offlineTranslatorEngine(draft, localLlmSupported) != TranslatorEngine.GOOGLE_ML_KIT || isMlKitPairSupported(draft.sourceLang, draft.targetLang)

    private fun mlKit(tag: String): OcrEngineKind? {
        val engine = when (baseLanguage(tag)) {
            "ja" -> OcrEngineKind.ML_KIT_JAPANESE
            "zh" -> OcrEngineKind.ML_KIT_CHINESE
            "ko" -> OcrEngineKind.ML_KIT_KOREAN
            else -> OcrEngineKind.ML_KIT_LATIN
        }
        return engine.takeIf { OcrLanguageCapability.supports(it, tag.trim().replace('_', '-')) }
    }

    private fun paddleFor(tag: String) = when (baseLanguage(tag)) {
        "ko" -> PaddleModelVersion.V5_KOREAN
        "ar" -> PaddleModelVersion.V5_ARABIC
        else -> PaddleModelVersion.V6_SMALL
    }

    fun ocrEngineForSourceLanguage(sourceLang: String) = mlKit(sourceLang) ?: OcrEngineKind.PADDLE_ONNX

    fun recommendedOcrEngine(draft: OnboardingDraft): OcrEngineKind {
        if (draft.usage == OnboardingUsage.DAILY) return ocrEngineForSourceLanguage(draft.sourceLang)
        if (usesJapaneseMangaOcr(draft)) return OcrEngineKind.MANGA_OCR_JA
        val code = draft.sourceLang.trim().replace('_', '-')
        return if (OcrLanguageCapability.supports(OcrEngineKind.PADDLE_ONNX, code, paddleModelVersion = paddleFor(code)))
            OcrEngineKind.PADDLE_ONNX else ocrEngineForSourceLanguage(code)
    }
    fun shouldRecommendPaddleOcr(draft: OnboardingDraft) = recommendedOcrEngine(draft) == OcrEngineKind.PADDLE_ONNX
    fun recommendedPaddleModelVersion(draft: OnboardingDraft): PaddleModelVersion? = when (recommendedOcrEngine(draft)) {
        OcrEngineKind.PADDLE_ONNX -> paddleFor(draft.sourceLang)
        OcrEngineKind.MANGA_OCR_JA -> PaddleModelVersion.V6_SMALL
        else -> null
    }
    fun needsRecommendedModelsDownload(draft: OnboardingDraft, localLlmSupported: Boolean = true) =
        shouldRecommendPaddleOcr(draft) || localLlmSupported && usesHyMt2MangaTranslation(draft)

    fun stepsFor(draft: OnboardingDraft, localLlmSupported: Boolean = true, mangaOcrReady: Boolean = false): List<OnboardingStep> {
        val cloud = draft.translationMethod == OnboardingTranslationMethod.CLOUD_LLM
        val pages = mutableListOf(OnboardingStep.WELCOME, OnboardingStep.SOURCE_LANGUAGE, OnboardingStep.TARGET_LANGUAGE, OnboardingStep.USAGE)
        pages += if (draft.usage == OnboardingUsage.MANGA) OnboardingStep.MANGA_DIRECTION else OnboardingStep.DISPLAY_MODE
        pages += OnboardingStep.TRANSLATION_METHOD
        if (usesJapaneseMangaOcr(draft)) {
            if (!cloud || !mangaOcrReady) pages += OnboardingStep.MANGA_OFFLINE_DOWNLOAD
        } else if (needsRecommendedModelsDownload(draft, localLlmSupported)) pages += OnboardingStep.RECOMMENDED_MODELS_DOWNLOAD
        if (cloud) pages += OnboardingStep.CLOUD_CONFIG
        else if (offlineTranslatorEngine(draft, localLlmSupported) == TranslatorEngine.GOOGLE_ML_KIT) pages += OnboardingStep.OFFLINE_LANGUAGE_DOWNLOAD
        pages += OnboardingStep.TTS
        pages += OnboardingStep.SUMMARY
        return pages
    }

    internal fun adjacentStepIndex(draft: OnboardingDraft, localLlmSupported: Boolean, mangaOcrReady: Boolean,
                                   currentStep: OnboardingStep, forward: Boolean): Int {
        val route = stepsFor(draft, localLlmSupported)
        val visible = if (mangaOcrReady) stepsFor(draft, localLlmSupported, true) else route
        val origin = route.indexOf(currentStep)
        require(origin >= 0)
        val indices = if (forward) origin + 1 until route.size else origin - 1 downTo 0
        for (i in indices) {
            val destination = visible.indexOf(route[i])
            if (destination >= 0) return destination
        }
        return if (forward) visible.lastIndex else 0
    }

    private fun httpUri(value: String): URI? {
        val uri = try { URI(value.trim()) } catch (_: URISyntaxException) { return null }
        return uri.takeIf { it.host != null && (it.scheme.equals("https", true) || it.scheme.equals("http", true)) }
    }

    private fun endpoint(value: String): String? {
        val uri = httpUri(value) ?: return null
        val host = uri.host?.lowercase(Locale.ROOT) ?: return null
        val scheme = uri.scheme?.lowercase(Locale.ROOT)
        if (scheme != "https" && scheme != "http" || uri.rawUserInfo != null || uri.rawQuery != null || uri.rawFragment != null) return null
        val port = when (uri.port) { -1 -> ""; 80 -> if (scheme == "http") "" else ":80"; 443 -> if (scheme == "https") "" else ":443"
            in 1..65535 -> ":${uri.port}"; else -> return null }
        return "$scheme://$host$port${uri.rawPath.orEmpty().trimEnd('/')}"
    }

    private val knownEndpoints by lazy {
        buildMap<Pair<CloudApiProtocol, String>, CloudProvider> {
            for (provider in CloudProvider.entries) for (address in listOfNotNull(provider.baseUrl, provider.internationalBaseUrl)) {
                endpoint(address)?.let { put(provider.protocol to it, provider) }
            }
        }
    }

    fun cloudConfigError(draft: OnboardingDraft): CloudConfigError? = when {
        draft.cloudBaseUrl.isBlank() -> CloudConfigError.BASE_URL_REQUIRED
        httpUri(draft.cloudBaseUrl) == null -> CloudConfigError.BASE_URL_INVALID
        draft.cloudApiKey.isBlank() -> CloudConfigError.API_KEY_REQUIRED
        draft.cloudModel.isBlank() -> CloudConfigError.MODEL_REQUIRED
        else -> null
    }

    fun cloudApiRegion(draft: OnboardingDraft): CloudApiRegion? {
        val address = endpoint(draft.cloudBaseUrl) ?: return null
        return CloudApiRegion.entries.firstOrNull { region -> draft.cloudProvider.baseUrlFor(region)?.let(::endpoint) == address }
    }
    fun selectCloudApiRegion(draft: OnboardingDraft, region: CloudApiRegion): OnboardingDraft {
        val url = draft.cloudProvider.baseUrlFor(region) ?: return draft
        return if (cloudApiRegion(draft) == region) draft else draft.copy(cloudBaseUrl = url, cloudApiKey = "")
    }
    fun selectCloudProvider(draft: OnboardingDraft, provider: CloudProvider) =
        if (provider == draft.cloudProvider) draft else draft.copy(cloudProvider = provider, cloudBaseUrl = provider.baseUrl, cloudApiKey = "", cloudModel = "")

    fun fromSettings(settings: Settings): OnboardingDraft {
        val anthropic = settings.translatorEngine == TranslatorEngine.ANTHROPIC
        val protocol = if (anthropic) CloudApiProtocol.ANTHROPIC else CloudApiProtocol.OPENAI
        val url = if (anthropic) settings.anthropicBaseUrl else settings.baseUrl
        val display = when {
            settings.renderMode == RenderMode.FLOATING_WINDOW -> OnboardingDisplayMode.FLOATING_WINDOW
            settings.overlayStyleMode == OverlayStyleMode.ADAPTIVE -> OnboardingDisplayMode.ADAPTIVE_OVERLAY
            else -> OnboardingDisplayMode.BELOW_SOURCE
        }
        val manga = settings.ocrEngine == OcrEngineKind.MANGA_OCR_JA || settings.translatorEngine == TranslatorEngine.LOCAL_SAKURA ||
            settings.overlayStyleMode == OverlayStyleMode.ADAPTIVE && settings.mergeAdjacentBlocks && settings.mergeStrength == MergeStrength.STANDARD
        val direction = when {
            settings.translationOutputFollowRecognition -> OnboardingMangaDirection.FOLLOW_RECOGNITION
            settings.translationOutputLayout == TranslationOutputLayout.VERTICAL && settings.translationOutputDirection == TranslationOutputDirection.RIGHT_TO_LEFT ->
                OnboardingMangaDirection.VERTICAL_RIGHT_TO_LEFT
            else -> OnboardingMangaDirection.HORIZONTAL_LEFT_TO_RIGHT
        }
        val tts = if (!settings.ttsEnabled) OnboardingTtsChoice.DISABLED else
            OnboardingTtsChoice.entries.firstOrNull { it.provider == settings.ttsProvider } ?: OnboardingTtsChoice.SYSTEM
        return OnboardingDraft(
            sourceLang = if (settings.sourceLang == Languages.AUTO.code) "ja" else settings.sourceLang,
            targetLang = if (settings.targetLang == Languages.AUTO.code) "zh-CN" else settings.targetLang,
            displayMode = display, usage = if (manga) OnboardingUsage.MANGA else OnboardingUsage.DAILY, mangaDirection = direction,
            translationMethod = if (settings.translatorEngine in localTranslators) OnboardingTranslationMethod.OFFLINE else OnboardingTranslationMethod.CLOUD_LLM,
            cloudProvider = endpoint(url)?.let { knownEndpoints[protocol to it] } ?: CloudProvider.CUSTOM,
            cloudBaseUrl = url, cloudApiKey = if (anthropic) settings.anthropicApiKey else settings.apiKey,
            cloudModel = if (anthropic) settings.anthropicModel else settings.model, ttsChoice = tts,
        )
    }

    fun apply(settings: Settings, draft: OnboardingDraft, localLlmSupported: Boolean = true): Settings {
        val manga = draft.usage == OnboardingUsage.MANGA
        val adaptive = manga || draft.displayMode == OnboardingDisplayMode.ADAPTIVE_OVERLAY
        val floating = !manga && draft.displayMode == OnboardingDisplayMode.FLOATING_WINDOW
        val cloud = draft.translationMethod == OnboardingTranslationMethod.CLOUD_LLM
        val anthropic = draft.cloudProvider.protocol == CloudApiProtocol.ANTHROPIC
        val merge = manga && baseLanguage(draft.sourceLang) != "ja"
        val direction = if (manga) draft.mangaDirection else OnboardingMangaDirection.FOLLOW_RECOGNITION
        val auto = direction == OnboardingMangaDirection.FOLLOW_RECOGNITION
        val vertical = direction == OnboardingMangaDirection.VERTICAL_RIGHT_TO_LEFT
        val ocr = recommendedOcrEngine(draft)
        val paddle = when (ocr) {
            OcrEngineKind.MANGA_OCR_JA -> PaddleModelVersion.V6_SMALL
            OcrEngineKind.PADDLE_ONNX -> paddleFor(draft.sourceLang)
            else -> settings.paddleModelVersion
        }
        val base = settings.copy(
            sourceLang = draft.sourceLang, targetLang = draft.targetLang, ocrEngine = ocr, paddleModelVersion = paddle,
            translatorEngine = if (!cloud) offlineTranslatorEngine(draft, localLlmSupported) else if (anthropic) TranslatorEngine.ANTHROPIC else TranslatorEngine.OPENAI,
            translationContextMode = if (cloud) TranslationContextMode.PAGE_CONTEXT else TranslationContextMode.FAST_PER_SEGMENT,
            renderMode = if (floating) RenderMode.FLOATING_WINDOW else RenderMode.BLOCKS,
            overlayStyleMode = if (adaptive) OverlayStyleMode.ADAPTIVE else OverlayStyleMode.FIXED,
            overlayPlacement = when { floating -> settings.overlayPlacement; adaptive -> OverlayPlacement.OVERLAP; else -> OverlayPlacement.BELOW },
            ttsEnabled = draft.ttsChoice != OnboardingTtsChoice.DISABLED, ttsProvider = draft.ttsChoice.provider ?: settings.ttsProvider,
            mergeAdjacentBlocks = merge, mergeStrength = if (merge) MergeStrength.STANDARD else settings.mergeStrength,
            translationOutputFollowRecognition = auto,
            translationOutputLayout = when { auto -> TranslationOutputLayout.FOLLOW_RECOGNITION; vertical -> TranslationOutputLayout.VERTICAL; else -> TranslationOutputLayout.HORIZONTAL },
            translationOutputDirection = when { auto -> TranslationOutputDirection.FOLLOW_RECOGNITION; vertical -> TranslationOutputDirection.RIGHT_TO_LEFT; else -> TranslationOutputDirection.LEFT_TO_RIGHT },
        )
        if (!cloud) return base
        val url = draft.cloudBaseUrl.trim()
        val key = draft.cloudApiKey.trim()
        val model = draft.cloudModel.trim()
        return if (anthropic) base.copy(anthropicBaseUrl = url, anthropicApiKey = key, anthropicModel = model)
            else base.copy(baseUrl = if (url.endsWith('/')) url else "$url/", apiKey = key, model = model)
    }
}
