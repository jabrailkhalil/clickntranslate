package dev.clickn.translate.onboarding

import androidx.lifecycle.ViewModel
import dagger.hilt.android.lifecycle.HiltViewModel
import dev.clickn.translate.data.PaddleModelVersion
import dev.clickn.translate.data.SettingsRepository
import dev.clickn.translate.download.ModelDownloadManager
import dev.clickn.translate.download.ModelDownloadSpec
import dev.clickn.translate.download.ModelReadiness
import dev.clickn.translate.download.ModelReadinessChecker
import dev.clickn.translate.llm.LlmModelKind
import dev.clickn.translate.translate.RoutingTranslator
import dev.clickn.translate.translate.TestResult
import dev.clickn.translate.translate.TranslatorConnectionTester
import javax.inject.Inject

@HiltViewModel
class OnboardingViewModel @Inject constructor(
    private val settingsRepository: SettingsRepository,
    private val routingTranslator: RoutingTranslator,
    private val connectionTester: TranslatorConnectionTester,
    private val modelReadinessChecker: ModelReadinessChecker,
    private val modelDownloadManager: ModelDownloadManager,
) : ViewModel() {
    suspend fun loadDraft(firstRun: Boolean): OnboardingDraft {
        if (firstRun) return OnboardingDraft()
        return OnboardingPolicy.fromSettings(settingsRepository.get())
    }

    suspend fun testCloudConnection(draft: OnboardingDraft): TestResult =
        connectionTester.test(OnboardingPolicy.apply(settingsRepository.get(), draft))

    suspend fun save(draft: OnboardingDraft) {
        val localLlmSupported = modelReadinessChecker.isLocalLlmSupported()
        settingsRepository.update { settings -> OnboardingPolicy.apply(settings, draft, localLlmSupported = localLlmSupported) }
    }

    fun isLocalLlmSupported() = modelReadinessChecker.isLocalLlmSupported()

    suspend fun downloadMlKitLanguagePair(sourceLang: String, targetLang: String) {
        routingTranslator.downloadMlKitLanguagePair(sourceLang, targetLang, settingsRepository.get().apiTimeoutSeconds)
    }

    suspend fun missingMlKitLanguageModels(sourceLang: String, targetLang: String): Set<String> =
        routingTranslator.getMissingMlKitLanguageModels(sourceLang, targetLang)

    fun recommendedModelsReadiness(draft: OnboardingDraft): RecommendedModelsReadiness {
        val version = if (OnboardingPolicy.shouldRecommendPaddleOcr(draft)) OnboardingPolicy.recommendedPaddleModelVersion(draft) else null
        val translation = if (OnboardingPolicy.usesHyMt2MangaTranslation(draft) && isLocalLlmSupported())
            modelReadinessChecker.llm(LlmModelKind.HY_MT2_1_8B_Q4_K_M) else null
        return RecommendedModelsReadiness(version, version?.let(modelReadinessChecker::paddle), translation)
    }

    fun mangaOfflineModelReadiness(includeSakura: Boolean): MangaOfflineModelReadiness {
        val detector = modelReadinessChecker.paddle(PaddleModelVersion.V6_SMALL)
        val reader = modelReadinessChecker.mangaOcr()
        val translator = if (includeSakura) modelReadinessChecker.llm(LlmModelKind.SAKURA_1_5B_Q4) else null
        return MangaOfflineModelReadiness(detector, reader, translator)
    }

    suspend fun downloadMissingRecommendedModels(draft: OnboardingDraft, onProgress: (String) -> Unit) =
        download(recommendedModelsDownloadSpecs(recommendedModelsReadiness(draft)), onProgress)

    suspend fun downloadMissingMangaOfflineModels(includeSakura: Boolean, onProgress: (String) -> Unit) =
        download(mangaOfflineDownloadSpecs(mangaOfflineModelReadiness(includeSakura)), onProgress)

    private suspend fun download(specs: List<ModelDownloadSpec>, onProgress: (String) -> Unit) {
        if (specs.isNotEmpty()) modelDownloadManager.enqueueIndependentlyAndAwait(specs, onProgress)
    }
}

data class RecommendedModelsReadiness(val paddleVersion: PaddleModelVersion?, val paddle: ModelReadiness?, val hyMt2: ModelReadiness?) {
    val includeHyMt2 get() = hyMt2 != null
    val paddleReady get() = paddle?.ready ?: true
    val hyMt2Ready get() = hyMt2?.ready ?: true
    val hyMt2Supported get() = hyMt2?.supported ?: true
    val allReady get() = paddleReady && hyMt2Ready
    val requiredModelsReady get() = hyMt2Ready
    val hasDownloadableModels get() = paddle?.downloadable == true || hyMt2?.downloadable == true
}

data class MangaOfflineModelReadiness(val paddle: ModelReadiness, val mangaOcr: ModelReadiness, val sakura: ModelReadiness?) {
    val paddleReady get() = paddle.ready
    val mangaOcrReady get() = mangaOcr.ready
    val includeSakura get() = sakura != null
    val sakuraReady get() = sakura?.ready ?: true
    val sakuraSupported get() = sakura?.supported ?: true
    val ocrReady get() = paddleReady && mangaOcrReady
    val allReady get() = ocrReady && sakuraReady
    val hasDownloadableModels get() = paddle.downloadable || mangaOcr.downloadable || sakura?.downloadable == true
}

private fun availableDownloads(vararg items: ModelReadiness?): List<ModelDownloadSpec> =
    items.mapNotNull { it?.takeIf(ModelReadiness::downloadable)?.spec }

internal fun mangaOfflineDownloadSpecs(readiness: MangaOfflineModelReadiness) =
    availableDownloads(readiness.paddle, readiness.mangaOcr, readiness.sakura)

internal fun recommendedModelsDownloadSpecs(readiness: RecommendedModelsReadiness) =
    availableDownloads(readiness.paddle, readiness.hyMt2)
