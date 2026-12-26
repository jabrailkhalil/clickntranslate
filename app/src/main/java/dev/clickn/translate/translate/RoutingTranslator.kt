package dev.clickn.translate.translate

import android.content.Context
import android.graphics.Bitmap
import android.os.SystemClock
import dagger.hilt.android.qualifiers.ApplicationContext
import dev.clickn.translate.R
import dev.clickn.translate.data.AppLocalePrefs
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.TranslatorEngine
import dev.clickn.translate.glossary.TranslationContextResolver
import dev.clickn.translate.llm.LlamaEngineHolder
import dev.clickn.translate.ocr.TextBlock
import dev.clickn.translate.util.RuntimePerformanceDiagnostics
import dev.clickn.translate.util.RuntimePerformanceKeyPolicy
import dev.clickn.translate.util.RuntimePerformanceStage
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.flow

@Singleton
class RoutingTranslator @Inject constructor(
    @ApplicationContext appContext: Context,
    private val openAi: OpenAiTranslator,
    private val anthropic: AnthropicTranslator,
    private val deepl: DeepLTranslator,
    private val niuTrans: NiuTransTranslator,
    private val youdaoPicTrans: YoudaoPicTransTranslator,
    private val google: GoogleTranslator,
    private val community: CommunityTranslator,
    private val googleMlKit: MlKitOnDeviceTranslator,
    private val volc: VolcTranslator,
    private val baiduFanyi: BaiduFanyiTranslator,
    private val tencent: TencentTranslator,
    private val sakura: SakuraGalTranslator,
    private val hyMt2: HyMt2Translator,
    private val llamaEngineHolder: LlamaEngineHolder,
    private val translationContextResolver: TranslationContextResolver,
    private val translationMemory: TranslationMemoryService,
    private val performanceDiagnostics: RuntimePerformanceDiagnostics,
) : Translator {
    private val backends = mapOf(
        TranslatorEngine.ANTHROPIC to anthropic, TranslatorEngine.OPENAI to openAi, TranslatorEngine.DEEPL to deepl,
        TranslatorEngine.LINGVA to community, TranslatorEngine.MYMEMORY to community, TranslatorEngine.LIBRETRANSLATE to community,
        TranslatorEngine.GOOGLE to google, TranslatorEngine.GOOGLE_ML_KIT to googleMlKit, TranslatorEngine.NIUTRANS to niuTrans,
        TranslatorEngine.VOLC to volc, TranslatorEngine.BAIDU_FANYI to baiduFanyi, TranslatorEngine.TENCENT to tencent,
        TranslatorEngine.YOUDAO_PICTRANS to youdaoPicTrans,
        TranslatorEngine.LOCAL_HY_MT2 to hyMt2, TranslatorEngine.LOCAL_SAKURA to sakura,
    )

    private val unsupportedSakuraPair = UnsupportedSakuraPair {
        AppLocalePrefs.wrap(appContext).getString(R.string.sakura_pair_action)
    }

    private fun engineFor(settings: Settings): Translator {
        val route = routedEngine(settings, llamaEngineHolder.isDeviceCapable()) ?: return unsupportedSakuraPair
        return backends.getValue(route)
    }

    // Metadata queries stay safe. Execution fails locally, including for previously saved profiles.
    internal class UnsupportedSakuraPair(private val message: () -> String) : Translator {
        private fun reject(): Nothing = throw TranslationException(message())
        // Retrying the same pair cannot help and could repeat OCR on a gallery image.
        override fun handlesTranslationFailureRetry(settings: Settings) = true
        override suspend fun translate(source: String, settings: Settings): String? = reject()
        override fun translateStream(source: String, settings: Settings): Flow<String> = flow { reject() }
        override suspend fun translateBatch(sources: List<String>, settings: Settings): List<String?> = reject()
        override suspend fun ocrAndTranslate(bitmap: Bitmap, settings: Settings): List<Pair<TextBlock, String>> = reject()
        override suspend fun testConnection(settings: Settings) = TestResult(false, message())
    }

    internal companion object {
        fun supportsSakuraSource(sourceLang: String) = sourceLang.trim().substringBefore('-').equals("ja", ignoreCase = true)
        fun supportsSakuraTarget(targetLang: String) = targetLang.trim().equals("zh-CN", ignoreCase = true)

        // Only an explicit provider selection may enable a remote translator.
        // On unsupported hardware keep the existing local capability error.
        fun routedEngine(settings: Settings, deviceCapable: Boolean): TranslatorEngine? =
            routedEngine(settings.translatorEngine, settings.sourceLang, settings.targetLang, deviceCapable)

        fun routedEngine(engine: TranslatorEngine, source: String, target: String, deviceCapable: Boolean): TranslatorEngine? {
            if (engine == TranslatorEngine.LOCAL_SAKURA && deviceCapable &&
                (!supportsSakuraSource(source) || !supportsSakuraTarget(target))) {
                return null
            }
            return engine
        }
    }

    private fun localText(text: String, settings: Settings): String =
        ChineseScriptNormalizer.normalizeForTarget(text, settings.targetLang)

    private suspend inline fun <T> timed(source: String, settings: Settings, kind: String, action: () -> T): T {
        val start = SystemClock.elapsedRealtime()
        val result = action()
        performanceDiagnostics.observe(stage = RuntimePerformanceStage.TRANSLATION, elapsedMs =
            (SystemClock.elapsedRealtime() - start).coerceAtLeast(0L), operationKey = RuntimePerformanceKeyPolicy.text(
                "${settings.translatorEngine.name}/${settings.translationContextMode.name}/$kind", 1, source.length))
        return result
    }

    private fun immediate(source: String, settings: Settings, recalled: String?): String? = when {
        recalled != null -> localText(recalled, settings)
        shouldPassthroughNumericTranslation(source) -> source
        else -> null
    }

    override suspend fun translate(source: String, settings: Settings): String? {
        performanceDiagnostics.beginTranslation()
        val existing = translationMemory.recall(source, settings)
        immediate(source, settings, existing?.correctedTranslation)?.let { return it }
        val request = translationContextResolver.enrich(source, settings)
        val answer = timed(source, request, "single") { engineFor(request).translate(source, request) }
        return answer?.let { localText(it, request) }
    }

    override fun translateStream(source: String, settings: Settings): Flow<String> = flow {
        performanceDiagnostics.beginTranslation()
        val existing = translationMemory.recall(source, settings)
        val quick = immediate(source, settings, existing?.correctedTranslation)
        if (quick != null) emit(quick) else {
            val request = translationContextResolver.enrich(source, settings)
            timed(source, request, "stream") {
                engineFor(request).translateStream(source, request).collect { emit(localText(it, request)) }
            }
        }
    }

    fun prefersBatchFor(settings: Settings): Boolean = engineFor(settings).let {
        if (it === niuTrans) niuTrans.prefersBatch(settings) else it.prefersBatch
    }
    fun supportsStructuredContextBatchFor(settings: Settings) = engineFor(settings).supportsStructuredContextBatch
    override fun handlesTranslationFailureRetry(settings: Settings) = engineFor(settings).handlesTranslationFailureRetry(settings)
    fun isEndToEndFor(settings: Settings) = engineFor(settings).isEndToEnd
    override suspend fun testConnection(settings: Settings) = engineFor(settings).testConnection(settings)

    suspend fun downloadMlKitLanguagePair(sourceLang: String, targetLang: String, timeoutSeconds: Int) =
        googleMlKit.ensureLanguagePairModelsDownloaded(sourceLang, targetLang, timeoutSeconds)
    suspend fun areMlKitLanguagePairModelsDownloaded(sourceLang: String, targetLang: String) =
        googleMlKit.areLanguagePairModelsDownloaded(sourceLang, targetLang)
    suspend fun getMissingMlKitLanguageModels(sourceLang: String, targetLang: String) =
        googleMlKit.getMissingLanguageModels(sourceLang, targetLang)
    suspend fun getDownloadedMlKitLanguageModels() = googleMlKit.getDownloadedLanguageModels()
    suspend fun deleteMlKitSourceLanguageModel(sourceLang: String, targetLang: String) =
        googleMlKit.deleteSourceLanguageModel(sourceLang, targetLang)

    internal suspend fun prewarmLocalModel(settings: Settings): LocalLlmPrewarmResult {
        val engine = engineFor(settings) as? LocalLlamaTranslator
        val decision = LocalLlmPrewarmPolicy.decide(engine != null, engine?.isPrewarmModelInstalled() ?: false)
        if (decision == LocalLlmPrewarmDecision.PREWARM) requireNotNull(engine).prewarm(settings)
        return LocalLlmPrewarmResult(decision, engine?.prewarmModelKind?.name)
    }

    override suspend fun translateBatch(sources: List<String>, settings: Settings): List<String?> =
        translateBatchIncremental(sources, settings) {}

    override suspend fun translateBatchIncremental(sources: List<String>, settings: Settings,
                                                  onUpdate: (BatchTranslationUpdate) -> Unit): List<String?> {
        if (sources.isEmpty()) return emptyList()
        performanceDiagnostics.beginTranslation()
        val promptScope = engineFor(settings).batchPromptScope(settings)
        val memory = translationMemory.recallBatch(sources, settings)
        val ready = sources.mapIndexed { i, text -> immediate(text, settings, memory.getOrNull(i)?.correctedTranslation) }
        val plan = RoutedBatch(sources, ready, promptScope == BatchPromptScope.SHARED_PAGE, onUpdate)
        plan.deliverAvailable()
        if (plan.input.isEmpty()) return ready
        val request = translationContextResolver.enrich(plan.input.joinToString("\n"), settings)
        val engine = engineFor(request)
        val result = engine.translateBatchIncremental(plan.input, request) { event ->
            plan.deliverBackend(event) { localText(it, request) }
        }
        return plan.finish(result) { localText(it, request) }
    }

    override suspend fun ocrAndTranslate(bitmap: Bitmap, settings: Settings): List<Pair<TextBlock, String>> {
        performanceDiagnostics.beginTranslation()
        val recognized = engineFor(settings).ocrAndTranslate(bitmap, settings)
        val corrections = translationMemory.recallBatch(recognized.map { it.first.text }, settings)
        return recognized.mapIndexed { i, (block, translated) ->
            block to localText(corrections.getOrNull(i)?.correctedTranslation ?: translated, settings)
        }
    }

    override suspend fun translateWord(source: String, settings: Settings): WordResult? = word(source, settings, compact = false)
    override suspend fun translateWordCompact(source: String, settings: Settings): WordResult? = word(source, settings, compact = true)
    private suspend fun word(source: String, settings: Settings, compact: Boolean): WordResult? {
        performanceDiagnostics.beginTranslation()
        val request = translationContextResolver.enrich(source, settings)
        val engine = engineFor(request)
        val answer = if (compact) engine.translateWordCompact(source, request) else engine.translateWord(source, request)
        if (answer == null || ChineseScriptNormalizer.targetScriptFor(request.targetLang) == null) return answer
        fun localize(s: String) = localText(s, request)
        return answer.copy(examples = answer.examples.map { it.copy(dst = localize(it.dst)) },
            fallbackTranslation = answer.fallbackTranslation?.let(::localize), pos = answer.pos.map(::localize),
            difficultyNotes = answer.difficultyNotes.map(::localize), definitions = answer.definitions.map(::localize),
            senses = answer.senses.map { it.copy(formNote = localize(it.formNote), definitions = it.definitions.map(::localize)) })
    }
}

/** Shared prompts receive the full page; isolated prompts receive only source rows requiring translation. */
internal class RoutedBatch(sources: List<String>, private val ready: List<String?>, shared: Boolean,
                           private val send: (BatchTranslationUpdate) -> Unit) {
    private val rows = when {
        ready.all { it != null } -> emptyList()
        shared -> sources.indices.toList()
        else -> sources.indices.filter { ready[it] == null }
    }
    val input: List<String> = if (rows.size == sources.size) sources else rows.map(sources::get)
    private val sent = BatchTranslationProgressState(sources.size)

    fun deliverAvailable() {
        ready.forEachIndexed { i, text -> if (text != null && sent.accept(i)) send(BatchTranslationUpdate(i, text, 0)) }
    }

    fun deliverBackend(event: BatchTranslationUpdate, normalize: (String) -> String) {
        val i = rows.getOrNull(event.index) ?: return
        if (sent.accept(i)) send(event.copy(index = i, text = ready[i] ?: event.text?.let(normalize)))
    }

    fun finish(backend: List<String?>, normalize: (String) -> String): List<String?> {
        val result = ready.toMutableList()
        rows.forEachIndexed { index, i ->
            val text = ready[i] ?: backend.getOrNull(index)?.let(normalize)
            result[i] = text
            if (sent.accept(i)) send(BatchTranslationUpdate(i, text))
        }
        return result
    }
}
