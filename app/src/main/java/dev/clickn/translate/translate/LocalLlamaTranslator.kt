// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.translate

import android.os.SystemClock
import com.arm.aichat.InferenceEngine
import dev.clickn.translate.BuildConfig
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.TranslationContextMode
import dev.clickn.translate.llm.LlamaEngineHolder
import dev.clickn.translate.llm.LlamaMultiSequence
import dev.clickn.translate.llm.LlamaPromptMetrics
import dev.clickn.translate.llm.LlmModelKind
import dev.clickn.translate.llm.LlmModelNotReadyException
import dev.clickn.translate.util.InferenceTiming
import dev.clickn.translate.util.RuntimePerformanceDiagnostics
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.flow
import timber.log.Timber

/** Adapts token streams and native batches to the application's text, streaming and OCR contracts. */
abstract class LocalLlamaTranslator(
    protected val holder: LlamaEngineHolder,
    private val cache: TranslationCache,
    private val performanceDiagnostics: RuntimePerformanceDiagnostics,
) : Translator {

    protected abstract val modelKind: LlmModelKind

    /** Selected when loading the model; individual requests can customize only the user prompt. */
    protected abstract val systemPrompt: String?
    protected abstract fun buildUserPrompt(source: String, settings: Settings): String

    /** Fit history with the model's tokenizer, keeping the most recent complete turns. */
    protected suspend fun trimContinuousHistoryForPrompts(promptSources: List<String>, settings: Settings): Settings {
        val context = settings.runtimeTranslationPromptContext
        val history = context.previousFrame
        if (settings.translationContextMode != TranslationContextMode.CONTINUOUS_CONTEXT || history.isEmpty() || promptSources.isEmpty()) return settings
        return holder.withEngineSession(modelKind, systemPrompt) {
            val capacity = minOf(settings.localLlmContextSize, LlamaPromptMetrics.contextSizeTokens())
            val allowance = (capacity.toLong() - settings.localLlmMaxNewTokens - CONTINUOUS_CONTEXT_HEADROOM_TOKENS)
                .coerceIn(0L, Int.MAX_VALUE.toLong()).toInt()
            fun count(source: String, candidate: Settings): Int =
                LlamaPromptMetrics.countUserPromptTokens(runtimePrompt(buildUserPrompt(source, candidate), candidate))
            val empty = settings.copy(runtimeTranslationPromptContext = context.copy(previousFrame = emptyList()))
            val base = promptSources.maxOf { count(it, empty) }
            val shortlist = DialogueHistoryTokenBudgetPolicy.selectNewest(history, (allowance - base).coerceAtLeast(0)) { turn ->
                val text = turn.translation?.let { "Source: ${turn.source}\nTranslation: $it" } ?: "Source: ${turn.source}"
                LlamaPromptMetrics.countTextTokens(text)
            }
            for (offset in shortlist.indices) {
                val tail = shortlist.subList(offset, shortlist.size)
                val withTurns = settings.copy(runtimeTranslationPromptContext = context.copy(previousFrame = tail))
                if (promptSources.all { count(it, withTurns) <= allowance }) return@withEngineSession withTurns
            }
            empty
        }
    }

    protected sealed interface GeneratedOutputValidation {
        data object Accepted : GeneratedOutputValidation

        sealed interface Invalid : GeneratedOutputValidation {
            val reason: String
        }

        data class Retryable(
            override val reason: String,
            val fallbackText: String,
        ) : Invalid

        data class Rejected(override val reason: String) : Invalid
    }

    private data class ResolvedGeneratedOutput(
        val text: String?,
        val cacheable: Boolean,
    ) {
        companion object {
            val FAILED = ResolvedGeneratedOutput(text = null, cacheable = false)
        }
    }

    /** Engines with a final-output policy must not expose unvalidated partial generations. */
    protected open val bufferGeneratedOutputUntilValidated: Boolean = false

    protected open fun outputValidation(
        source: String,
        output: String,
        userPrompt: String,
        settings: Settings,
    ): GeneratedOutputValidation = GeneratedOutputValidation.Accepted

    /** Engine-specific, conservative output cleanup applied before validation and caching. */
    protected open fun normalizeGeneratedOutput(
        source: String,
        output: String,
        userPrompt: String,
        settings: Settings,
    ): String = output

    /** Returns a narrower one-shot recovery prompt, or null when this output must fail closed. */
    protected open fun outputRecoveryPrompt(
        source: String,
        rejectedUserPrompt: String,
        settings: Settings,
        rejection: GeneratedOutputValidation.Invalid,
    ): String? = null

    /** Per-sequence native line cap; zero keeps the engine's normal unlimited-line behavior. */
    protected open fun nativeBatchMaxOutputLines(
        source: String,
        userPrompt: String,
        settings: Settings,
    ): Int = 0

    /** Strict native limit markers are only safe for engines that reject them before publishing. */
    protected open val markNativeBatchLineLimitAsInvalid: Boolean = false

    internal val prewarmModelKind: LlmModelKind get() = modelKind

    internal fun isPrewarmModelInstalled(): Boolean = holder.isModelInstalled(modelKind)

    internal suspend fun prewarm(settings: Settings) {
        val startedAt = SystemClock.elapsedRealtime()
        var modelReadyAt = startedAt
        var outputPieces = 0
        holder.withEngineSession(modelKind, systemPrompt) { engine ->
            modelReadyAt = SystemClock.elapsedRealtime()
            engine.sendUserPrompt(
                buildUserPrompt(PREWARM_SOURCE, settings),
                PREWARM_PREDICT_LENGTH,
            ).collect { outputPieces++ }
        }
        val finishedAt = SystemClock.elapsedRealtime()
        holder.touch()
        Timber.tag(PERF_TAG).i(
            "prewarm completed kind=%s modelReadyMs=%d inferenceMs=%d totalMs=%d pieces=%d",
            modelKind.name,
            InferenceTiming.elapsedMs(startedAt, modelReadyAt),
            InferenceTiming.elapsedMs(modelReadyAt, finishedAt),
            InferenceTiming.elapsedMs(startedAt, finishedAt),
            outputPieces,
        )
    }

    override val prefersBatch: Boolean get() = BuildConfig.LOCAL_LLM_BATCH_SIZE > 1

    override fun handlesTranslationFailureRetry(settings: Settings): Boolean = true

    override suspend fun translateBatch(
        sources: List<String>,
        settings: Settings,
    ): List<String?> = translateBatchIncremental(sources, settings) { }

    override suspend fun translateBatchIncremental(
        sources: List<String>,
        settings: Settings,
        onUpdate: (BatchTranslationUpdate) -> Unit,
    ): List<String?> {
        val caller = currentCoroutineContext()
        caller.ensureActive()
        val delivery = LocalBatchDelivery(sources.size, onUpdate)
        val keys by lazy(LazyThreadSafetyMode.NONE) { requestCacheKeys(settings) }
        val waiting = LinkedHashMap<String, BatchPending>()
        for ((index, source) in sources.withIndex()) {
            caller.ensureActive()
            if (source.isBlank()) {
                delivery.finish(index, null, 0)
                continue
            }
            val prompt = runtimePrompt(buildUserPrompt(source, settings), settings)
            val key = keys.initial(source, prompt)
            val existing = waiting[key]
            if (existing != null) {
                existing.resultIndexes.add(index)
                continue
            }
            val item = BatchPending(source, prompt, key, mutableListOf(index))
            val hit = cachedItem(item, settings)
            if (hit == null) waiting[key] = item else delivery.finish(index, hit, 0)
        }
        if (waiting.isEmpty()) return delivery.results
        val queued = SystemClock.elapsedRealtime()
        holder.withEngineSession(modelKind, systemPrompt) { engine ->
            val ready = SystemClock.elapsedRealtime()
            val loaded = holder.loadedModelFingerprint(modelKind)
            val pending = waiting.values.mapNotNull { original ->
                caller.ensureActive()
                val key = keys.inSession(original.source, original.individualPrompt, original.cacheKey, loaded)
                val item = if (key == original.cacheKey) original else original.copy(cacheKey = key)
                val hit = cachedItem(item, settings)
                if (hit == null) item else {
                    delivery.finish(item.resultIndexes, hit, 0)
                    null
                }
            }
            if (pending.isEmpty()) return@withEngineSession
            val plans = planBatch(pending, settings)
            val retry = ArrayList<BatchOutputRecovery>()
            fun accept(item: BatchPending, value: String?, elapsed: Long) {
                val review = reviewOutput(item.source, item.individualPrompt, value, settings, "batch-initial")
                val rejected = review.rejection
                if (rejected != null && settings.retryFailedTranslation) {
                    retry.add(BatchOutputRecovery(item, rejected, elapsed))
                } else {
                    val outcome = if (rejected == null) review.accepted() else terminalFallback(rejected, item.source, "batch-initial")
                    publishBatch(delivery, item, outcome, settings, elapsed)
                }
            }

            for ((groupIndex, group) in plans.withIndex()) {
                val loadTime = if (groupIndex == 0) InferenceTiming.elapsedMs(queued, ready) else 0
                val started = SystemClock.elapsedRealtime()
                val parallel = if (group.nativeBatch) generateGroup(group, settings, started, loadTime) else null
                if (parallel != null) {
                    val elapsed = InferenceTiming.elapsedMs(started, SystemClock.elapsedRealtime())
                    group.items.forEachIndexed { index, item -> accept(item, parallel[index], elapsed) }
                    continue
                }
                for (item in group.items) {
                    val start = SystemClock.elapsedRealtime()
                    val output = generateLocked(engine, item.individualPrompt, settings.localLlmMaxNewTokens,
                        if (group.nativeBatch) "native-fallback" else "native-single", item.source,
                        if (group.nativeBatch) 0 else loadTime, if (groupIndex == 0 && !group.nativeBatch) ready else start)
                    accept(item, output, InferenceTiming.elapsedMs(start, SystemClock.elapsedRealtime()))
                }
            }
            for ((item, reason, initialElapsed) in retry) {
                val start = SystemClock.elapsedRealtime()
                val answer = recoverRejectedOutputLocked(engine, item.source, item.individualPrompt, reason, settings)
                publishBatch(delivery, item, answer, settings,
                    initialElapsed + InferenceTiming.elapsedMs(start, SystemClock.elapsedRealtime()))
            }
            holder.touch()
        }
        return delivery.results
    }

    private fun cachedItem(item: BatchPending, settings: Settings): String? =
        cache.get(item.cacheKey, settings)?.let {
            validatedCachedOutput(item.source, item.individualPrompt, it, item.cacheKey, settings)
        }

    private fun publishBatch(
        delivery: LocalBatchDelivery, item: BatchPending, answer: ResolvedGeneratedOutput, settings: Settings, elapsed: Long,
    ) {
        if (answer.cacheable && answer.text != null) cache.put(item.cacheKey, answer.text, settings)
        delivery.finish(item.resultIndexes, answer.text, elapsed)
    }

    private fun planBatch(items: List<BatchPending>, settings: Settings): List<LocalLlmNativeBatchPlan<BatchPending>> =
        LocalLlmNativeBatchPolicy.plan(items, BuildConfig.LOCAL_LLM_BATCH_SIZE, settings.localLlmContextSize,
            LlamaPromptMetrics.contextSizeTokens(), LlamaPromptMetrics.systemPromptTokens(), LlamaPromptMetrics.batchSizeTokens(),
            LlamaPromptMetrics.sequenceCapacity(), settings.localLlmMaxNewTokens,
            { LlamaPromptMetrics.countUserPromptTokens(it.individualPrompt) },
            { group -> LlamaPromptMetrics.effectiveUserPromptBatchTokens(Array(group.size) { group[it].individualPrompt }) })

    private suspend fun generateGroup(
        group: LocalLlmNativeBatchPlan<BatchPending>, settings: Settings, started: Long, loadTime: Long,
    ): List<String?>? {
        val items = group.items
        val lineCaps = items.map { nativeBatchMaxOutputLines(it.source, it.individualPrompt, settings).coerceAtLeast(0) }
        val result = LlamaMultiSequence.generateWithMetrics(
            prompts = items.map(BatchPending::individualPrompt),
            predictLengths = List(items.size) { settings.localLlmMaxNewTokens },
            maxOutputLines = lineCaps,
            markLimitAsInvalid = markNativeBatchLineLimitAsInvalid && lineCaps.any { it > 0 },
        )
        val elapsed = InferenceTiming.elapsedMs(started, SystemClock.elapsedRealtime())
        Timber.tag(PERF_TAG).i("native batch kind=%s size=%d tokens=%d kv=%d ms=%d success=%s",
            modelKind.name, items.size, group.decodedPromptTokens, group.requiredKvTokens, elapsed, result != null)
        if (result == null || result.outputs.size != items.size) return null
        recordBatchMetrics(result, elapsed, loadTime) { LlamaPromptMetrics.systemPromptTokens() + group.decodedPromptTokens }
        return result.outputs.map { it.trim().takeIf(String::isNotEmpty) }
    }

    private inline fun recordBatchMetrics(result: LlamaMultiSequence.Result, elapsed: Long, loadTime: Long, inputCount: () -> Int) {
        if (!performanceDiagnostics.isPerformanceOverlayEnabled()) return
        val stats = result.metrics
        if (stats != null) {
            performanceDiagnostics.recordLlmInferencePhases(stats.initMs, stats.prefillMs, stats.decodeMs,
                stats.totalMs, stats.inputTokens, stats.outputTokens)
        } else {
            val outputTokens = result.outputs.sumOf { text ->
                LlamaPromptMetrics.countTextTokens(text.replace(LlamaMultiSequence.TOKEN_LIMIT_SENTINEL, "")).coerceAtLeast(0)
            }
            performanceDiagnostics.recordLlmInference(firstTokenMs = null, totalMs = elapsed,
                inputTokens = inputCount(), outputTokens = outputTokens, initMs = loadTime.toDouble())
        }
    }

    override suspend fun translate(source: String, settings: Settings): String? = selection(source, settings, null)

    override fun translateStream(source: String, settings: Settings): Flow<String> = flow {
        selection(source, settings) { emit(it) }
    }

    private suspend fun selection(source: String, settings: Settings, publish: (suspend (String) -> Unit)?): String? {
        currentCoroutineContext().ensureActive()
        if (source.isBlank()) return null
        val prompt = runtimePrompt(buildUserPrompt(source, settings), settings)
        val keys = requestCacheKeys(settings)
        val initial = keys.initial(source, prompt)
        fun lookup(key: String) = cache.get(key, settings)?.let { validatedCachedOutput(source, prompt, it, key, settings) }
        val early = lookup(initial)
        if (early != null) {
            publish?.invoke(early)
            return early
        }
        val queued = SystemClock.elapsedRealtime()
        return holder.withEngineSession(modelKind, systemPrompt) { engine ->
            val ready = SystemClock.elapsedRealtime()
            val key = keys.inSession(source, prompt, initial, holder.loadedModelFingerprint(modelKind))
            val available = lookup(key)
            if (available != null) {
                publish?.invoke(available)
                return@withEngineSession available
            }
            val generated = generateLockedResult(
                engine, prompt, settings.localLlmMaxNewTokens, if (publish == null) "full" else "stream",
                source, InferenceTiming.elapsedMs(queued, ready), ready,
                partial = if (bufferGeneratedOutputUntilValidated) null else publish,
            )
            holder.touch()
            val outcome = validateAndRecoverOutputLocked(engine, source, prompt, generated.text, settings)
            val text = outcome.text ?: return@withEngineSession null
            if (bufferGeneratedOutputUntilValidated) publish?.invoke(text)
            if (outcome.cacheable) cache.put(key, text, settings)
            text
        }
    }

    protected data class GenerationResult(val text: String?, val outputPieces: Int, val hitTokenLimit: Boolean)

    protected data class UncachedGenerationRequest(
        val userPrompt: String,
        val sourceForLog: String,
        val mode: String,
        val predictLength: Int,
        val maxOutputLines: Int = 0,
    )

    protected suspend fun generateUncached(userPrompt: String, sourceForLog: String, settings: Settings, mode: String): String? =
        generateUncachedResult(userPrompt, sourceForLog, settings, mode).text

    protected suspend fun generateUncachedResult(
        userPrompt: String, sourceForLog: String, settings: Settings, mode: String,
        predictLength: Int = settings.localLlmMaxNewTokens,
    ): GenerationResult {
        val queued = SystemClock.elapsedRealtime()
        return holder.withEngineSession(modelKind, systemPrompt) { engine ->
            val ready = SystemClock.elapsedRealtime()
            generateLockedResult(engine, runtimePrompt(userPrompt, settings), predictLength, mode, sourceForLog,
                InferenceTiming.elapsedMs(queued, ready), ready).also { holder.touch() }
        }
    }

    protected suspend fun generateUncachedBatchResults(
        requests: List<UncachedGenerationRequest>, settings: Settings, markLimitAsInvalid: Boolean,
    ): List<GenerationResult>? {
        if (requests.isEmpty()) return emptyList()
        val queued = SystemClock.elapsedRealtime()
        return holder.withEngineSession(modelKind, systemPrompt) {
            val started = SystemClock.elapsedRealtime()
            val prompts = requests.map { runtimePrompt(it.userPrompt, settings) }
            val result = LlamaMultiSequence.generateWithMetrics(prompts, requests.map { it.predictLength.coerceAtLeast(1) },
                requests.map { it.maxOutputLines.coerceAtLeast(0) }, markLimitAsInvalid) ?: return@withEngineSession null
            if (result.outputs.size != requests.size) return@withEngineSession null
            val elapsed = InferenceTiming.elapsedMs(started, SystemClock.elapsedRealtime())
            recordBatchMetrics(result, elapsed, InferenceTiming.elapsedMs(queued, started)) {
                LlamaPromptMetrics.systemPromptTokens() + LlamaPromptMetrics.effectiveUserPromptBatchTokens(prompts.toTypedArray())
            }
            holder.touch()
            result.outputs.mapIndexed { index, raw ->
                val limited = LlamaMultiSequence.TOKEN_LIMIT_SENTINEL in raw
                GenerationResult(raw.trim().takeIf(String::isNotEmpty), if (limited) requests[index].predictLength else 0, limited)
            }
        }
    }

    private suspend fun generateLocked(
        engine: InferenceEngine, userPrompt: String, predictLength: Int, mode: String,
        sourceForLog: String, modelReadyMs: Long, queuedAt: Long,
    ): String? = generateLockedResult(engine, userPrompt, predictLength, mode, sourceForLog, modelReadyMs, queuedAt).text

    private suspend fun generateLockedResult(
        engine: InferenceEngine, userPrompt: String, predictLength: Int, mode: String, sourceForLog: String,
        modelReadyMs: Long, queuedAt: Long, partial: (suspend (String) -> Unit)? = null,
    ): GenerationResult {
        val start = SystemClock.elapsedRealtime()
        var first: Long? = null
        var pieces = 0
        val assembled = StringBuilder()
        engine.sendUserPrompt(userPrompt, predictLength.coerceAtLeast(1)).collect { piece ->
            if (pieces == 0) first = SystemClock.elapsedRealtime()
            pieces++
            assembled.append(piece)
            if (partial != null) partial(assembled.toString())
        }
        logGeneration(mode, sourceForLog, userPrompt, assembled.length, modelReadyMs, queuedAt, start,
            first, SystemClock.elapsedRealtime(), pieces, predictLength)
        return GenerationResult(assembled.toString().trim().takeIf(String::isNotEmpty), pieces, pieces >= predictLength)
    }

    private data class OutputReview(val normalized: String?, val rejection: GeneratedOutputValidation.Invalid?) {
        fun accepted() = ResolvedGeneratedOutput(normalized, cacheable = normalized != null && rejection == null)
    }

    private fun reviewOutput(
        source: String, prompt: String, output: String?, settings: Settings, phase: String,
    ): OutputReview {
        if (output == null) return OutputReview(null, GeneratedOutputValidation.Rejected("EMPTY"))
        val text = normalizeGeneratedOutputIfNeeded(source, output, prompt, settings)
        val limit = nativeTruncationMarker(source, output)
        val verdict = if (limit == null) outputValidation(source, text, prompt, settings)
            else GeneratedOutputValidation.Rejected(limit)
        if (verdict is GeneratedOutputValidation.Invalid) {
            logOutputPolicyRejection(phase, source, text, verdict)
            return OutputReview(text, verdict)
        }
        return OutputReview(text, null)
    }

    private fun validatedCachedOutput(source: String, userPrompt: String, cached: String, cacheKey: String, settings: Settings): String? {
        val review = reviewOutput(source, userPrompt, cached, settings, "cache")
        if (review.rejection == null) return review.normalized
        cache.remove(cacheKey)
        return null
    }

    private suspend fun validateAndRecoverOutputLocked(
        engine: InferenceEngine, source: String, userPrompt: String, generated: String?, settings: Settings,
    ): ResolvedGeneratedOutput {
        val review = reviewOutput(source, userPrompt, generated, settings, "initial")
        val reason = review.rejection ?: return review.accepted()
        return if (settings.retryFailedTranslation) recoverRejectedOutputLocked(engine, source, userPrompt, reason, settings)
        else terminalFallback(reason, source, "initial")
    }

    private suspend fun recoverRejectedOutputLocked(
        engine: InferenceEngine, source: String, rejectedUserPrompt: String, rejection: GeneratedOutputValidation.Invalid, settings: Settings,
    ): ResolvedGeneratedOutput {
        val instruction = outputRecoveryPrompt(source, rejectedUserPrompt, settings, rejection)
            ?: return terminalFallback(rejection, source, "recovery-unavailable")
        val prompt = runtimePrompt(instruction, settings)
        val retried = generateLocked(engine, prompt, settings.localLlmMaxNewTokens, "output-policy-retry", source, 0,
            SystemClock.elapsedRealtime()) ?: return terminalFallback(rejection, source, "recovery-empty")
        val review = reviewOutput(source, prompt, retried, settings, "retry")
        val reason = review.rejection ?: return review.accepted()
        return terminalFallback(reason, source, "retry")
    }

    private fun terminalFallback(reason: GeneratedOutputValidation.Invalid, source: String, phase: String): ResolvedGeneratedOutput {
        if (reason is GeneratedOutputValidation.Retryable) {
            Timber.tag(PERF_TAG).i("preserve source kind=%s phase=%s reason=%s chars=%d",
                modelKind.name, phase, reason.reason, source.length)
            return ResolvedGeneratedOutput(reason.fallbackText, cacheable = false)
        }
        return ResolvedGeneratedOutput.FAILED
    }

    private fun logOutputPolicyRejection(phase: String, source: String, output: String, rejection: GeneratedOutputValidation.Invalid) {
        Timber.tag(PERF_TAG).w("rejected kind=%s phase=%s reason=%s sourceChars=%d resultChars=%d",
            modelKind.name, phase, rejection.reason, source.length, output.length)
    }

    private fun normalizeGeneratedOutputIfNeeded(source: String, output: String, userPrompt: String, settings: Settings): String =
        normalizeGeneratedOutput(source, output, userPrompt, settings)

    private fun logGeneration(
        mode: String,
        source: String,
        userPrompt: String,
        outputChars: Int,
        modelReadyMs: Long,
        queuedAt: Long,
        startedAt: Long,
        firstOutputAt: Long?,
        finishedAt: Long,
        outputPieces: Int,
        maxNewTokens: Int,
    ) {
        val timing = InferenceTiming.generation(
            queuedAtMs = queuedAt,
            startedAtMs = startedAt,
            firstOutputAtMs = firstOutputAt,
            finishedAtMs = finishedAt,
            outputPieces = outputPieces,
        )
        if (performanceDiagnostics.isPerformanceOverlayEnabled()) {
            performanceDiagnostics.recordLlmInference(
                firstTokenMs = timing.firstOutputMs,
                totalMs = timing.totalMs,
                inputTokens = LlamaPromptMetrics.systemPromptTokens() +
                    LlamaPromptMetrics.countUserPromptTokens(userPrompt),
                outputTokens = outputPieces,
                initMs = modelReadyMs.toDouble(),
            )
        }
        Timber.tag(PERF_TAG).i(
            "generate kind=%s mode=%s modelReadyMs=%d queueMs=%d firstTokenMs=%d totalMs=%d " +
                "pieces=%d piecesPerSec=%s inputChars=%d outputChars=%d maxNewTokens=%d",
            modelKind.name,
            mode,
            modelReadyMs,
            timing.queueMs,
            timing.firstOutputMs ?: -1L,
            timing.totalMs,
            outputPieces,
            timing.outputPiecesPerSecond?.let { String.format(java.util.Locale.US, "%.2f", it) } ?: "n/a",
            source.length,
            outputChars,
            maxNewTokens,
        )
    }

    private fun requestCacheKeys(settings: Settings) =
        LocalModelCacheKeys(holder.installedModelFingerprint(modelKind)) { source, prompt, fingerprint ->
            LocalLlamaTranslationCacheKey.build(
                cache = cache, source = source, modelKind = modelKind,
                sourceLang = settings.sourceLang, targetLang = settings.targetLang,
                maxNewTokens = settings.localLlmMaxNewTokens, systemPrompt = systemPrompt,
                userPrompt = prompt, installedModelFingerprint = fingerprint,
            )
        }

    protected open fun runtimePrompt(basePrompt: String, settings: Settings): String =
        if (settings.runtimeTranslationContext.isBlank()) {
            basePrompt
        } else {
            settings.runtimeTranslationContext + "\n\n" + basePrompt
        }

    override suspend fun testConnection(settings: Settings): TestResult {
        return try {
            holder.withEngineSession(modelKind, systemPrompt) { }
            TestResult(true, "Model loaded: ${modelKind.displayName}")
        } catch (unavailable: LlmModelNotReadyException) {
            TestResult(false, unavailable.message.orEmpty())
        } catch (cancelled: kotlinx.coroutines.CancellationException) {
            throw cancelled
        } catch (failure: Exception) {
            TestResult(false, "${failure.javaClass.simpleName}: ${failure.message}")
        } catch (missingBackend: LinkageError) {
            TestResult(false, "${missingBackend.javaClass.simpleName}: ${missingBackend.message}")
        }
    }

    private data class BatchPending(
        val source: String,
        val individualPrompt: String,
        val cacheKey: String,
        val resultIndexes: MutableList<Int> = mutableListOf(),
    )

    private data class BatchOutputRecovery(
        val item: BatchPending,
        val rejection: GeneratedOutputValidation.Invalid,
        val initialElapsedMs: Long,
    )

    companion object {
        private const val PERF_TAG = "LocalLlmPerf"
        private const val PREWARM_SOURCE = "こんにちは"
        private const val PREWARM_PREDICT_LENGTH = 1
        private const val CONTINUOUS_CONTEXT_HEADROOM_TOKENS = 64
    }
}

/** Native limit markers are control data. The source can also legitimately quote a marker. */
internal fun nativeTruncationMarker(source: String, output: String): String? {
    if ("<|clicktranslate_" !in output) return null
    fun hasExtra(marker: String): Boolean {
        var sourceStart = 0
        var resultStart = 0
        while (true) {
            val found = output.indexOf(marker, resultStart)
            if (found < 0) return false
            val original = source.indexOf(marker, sourceStart)
            if (original < 0) return true
            resultStart = found + marker.length
            sourceStart = original + marker.length
        }
    }
    return when {
        hasExtra(LlamaMultiSequence.TOKEN_LIMIT_SENTINEL) -> "NATIVE_TOKEN_LIMIT"
        hasExtra(LlamaMultiSequence.LINE_LIMIT_SENTINEL) -> "NATIVE_LINE_LIMIT"
        else -> null
    }
}

internal class LocalModelCacheKeys(
    private val observed: String?,
    private val build: (source: String, prompt: String, fingerprint: String?) -> String,
) {
    fun initial(source: String, prompt: String): String = build(source, prompt, observed)

    fun inSession(source: String, prompt: String, initial: String, loaded: String): String =
        if (loaded == observed) initial else build(source, prompt, loaded)
}

/** Each OCR position, including repeated text or an empty result, completes exactly once. */
internal class LocalBatchDelivery(size: Int, private val notify: (BatchTranslationUpdate) -> Unit) {
    val results = MutableList<String?>(size) { null }
    private val finished = BooleanArray(size)

    fun finish(index: Int, text: String?, elapsed: Long) {
        if (finished[index]) return
        finished[index] = true
        results[index] = text
        notify(BatchTranslationUpdate(index, text, elapsedMs = elapsed.coerceAtLeast(0)))
    }

    fun finish(indices: Iterable<Int>, text: String?, elapsed: Long) {
        indices.forEach { finish(it, text, elapsed) }
    }
}
