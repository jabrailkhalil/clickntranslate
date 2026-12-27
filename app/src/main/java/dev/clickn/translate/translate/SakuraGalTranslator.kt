package dev.clickn.translate.translate

import android.os.SystemClock
import timber.log.Timber
import dev.clickn.translate.data.LogRepository
import dev.clickn.translate.data.Settings
import dev.clickn.translate.llm.LlamaEngineHolder
import dev.clickn.translate.llm.LlamaPromptMetrics
import dev.clickn.translate.llm.LlmModelKind
import dev.clickn.translate.util.RuntimePerformanceDiagnostics
import javax.inject.Inject
import javax.inject.Singleton
import kotlin.coroutines.CoroutineContext
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive

internal class SakuraPageProgress(
    count: Int,
    private val owner: CoroutineContext,
    private val onUpdate: (BatchTranslationUpdate) -> Unit,
) {
    val results = MutableList<String?>(count) { null }

    fun accept(update: BatchTranslationUpdate) {
        owner.ensureActive()
        results[update.index] = update.text
        onUpdate(update)
        owner.ensureActive()
    }
}

internal fun sakuraPageGroups(sources: List<String>, limit: Int, tokenize: (String) -> Int): List<SakuraContextGroup> {
    val groups = mutableListOf<SakuraContextGroup>()
    var index = 0
    while (index < sources.size) {
        if (sources[index].isBlank()) {
            index++
            continue
        }
        val start = index
        while (index < sources.size && sources[index].isNotBlank()) index++
        val run = sources.subList(start, index)
        val part = SakuraContextBatchPolicy.groups(run, limit, tokenize).orEmpty()
        for (group in part) groups += SakuraContextGroup(start + group.startIndex, group.sourceLines)
    }
    return groups
}

@Singleton
class SakuraGalTranslator @Inject constructor(
    holder: LlamaEngineHolder,
    cache: TranslationCache,
    performanceDiagnostics: RuntimePerformanceDiagnostics,
    private val logRepository: LogRepository,
) : LocalLlamaTranslator(holder, cache, performanceDiagnostics) {
    override val modelKind = LlmModelKind.SAKURA_1_5B_Q4
    override val prefersBatch = true
    override val bufferGeneratedOutputUntilValidated = true
    override val systemPrompt = "你是一个轻小说翻译模型，可以流畅通顺地以日本轻小说的风格将日文翻译成简体中文，并联系上下文正确使用人称代词，不擅自添加原文中没有的代词。"

    override fun batchPromptScope(settings: Settings): BatchPromptScope =
        SakuraBatchPromptScopePolicy.resolve(settings.translationContextMode)

    override fun buildUserPrompt(source: String, settings: Settings): String = SakuraPromptPolicy.build(
        source, SakuraBatchPromptScopePolicy.promptContext(settings.translationContextMode, settings.runtimeTranslationPromptContext),
    )

    override fun runtimePrompt(basePrompt: String, settings: Settings): String = basePrompt

    private fun forbidden(prompt: String) = listOf(
        systemPrompt, prompt, SakuraPromptPolicy.BASIC_INSTRUCTION, SakuraPromptPolicy.GLOSSARY_HEADER, SakuraPromptPolicy.GLOSSARY_INSTRUCTION,
    )

    override fun outputValidation(source: String, output: String, userPrompt: String, settings: Settings): GeneratedOutputValidation {
        val line = SakuraOutputPolicy.validateLineDetailed(source, output, forbidden(userPrompt))
        if (line.accepted) return GeneratedOutputValidation.Accepted
        val reason = "SAKURA:" + line.rejectionReason
        return if (line.retryable) GeneratedOutputValidation.Retryable(reason, line.text ?: source)
        else GeneratedOutputValidation.Rejected(reason)
    }

    override fun outputRecoveryPrompt(
        source: String,
        rejectedUserPrompt: String,
        settings: Settings,
        rejection: GeneratedOutputValidation.Invalid,
    ): String? = if (batchPromptScope(settings) == BatchPromptScope.ISOLATED_ITEMS) buildUserPrompt(source, settings) else null

    override suspend fun translateBatchIncremental(
        sources: List<String>,
        settings: Settings,
        onUpdate: (BatchTranslationUpdate) -> Unit,
    ): List<String?> {
        val progress = SakuraPageProgress(sources.size, currentCoroutineContext(), onUpdate)
        return translatePage(sources, settings, progress, progress::accept)
    }

    private suspend fun translatePage(
        sources: List<String>,
        settings: Settings,
        progress: SakuraPageProgress,
        onUpdate: (BatchTranslationUpdate) -> Unit,
    ): List<String?> {
        currentCoroutineContext().ensureActive()
        val promptScope = batchPromptScope(settings)
        val budgetedSettings = trimContinuousHistoryForPrompts(sources, settings)
        if (promptScope == BatchPromptScope.ISOLATED_ITEMS || sources.none(String::isNotBlank)) {
            return super.translateBatchIncremental(sources, budgetedSettings, onUpdate)
        }
        val start = SystemClock.elapsedRealtime()
        sources.forEachIndexed { index, source ->
            if (source.isBlank()) onUpdate(BatchTranslationUpdate(index, null, 0))
        }
        val sourceTokens = mutableMapOf<String, Int>()
        val outputBudgetPlan = holder.withEngineSession(modelKind, systemPrompt) {
            val room = (budgetedSettings.localLlmContextSize.toLong() - budgetedSettings.localLlmMaxNewTokens - CONTEXT_HEADROOM_TOKENS)
                .coerceIn(MINIMUM_PROMPT_TOKEN_BUDGET.toLong(), Int.MAX_VALUE.toLong()).toInt()
            val groups = sakuraPageGroups(sources, room) { text ->
                LlamaPromptMetrics.countUserPromptTokens(buildUserPrompt(text, budgetedSettings))
            }
            SakuraOutputBudgetGroupingPolicy.plan(groups, budgetedSettings.localLlmMaxNewTokens) { text ->
                sourceTokens.getOrPut(text) { LlamaPromptMetrics.countTextTokens(text) }
            }
        }
        val pending = linkedSetOf<Int>()
        for (group in outputBudgetPlan.groups) {
            currentCoroutineContext().ensureActive()
            val initial = generateGroups(listOf(group), budgetedSettings, sourceTokens, SakuraRetryStage.INITIAL)
            val retry = evaluate(initial.single(), budgetedSettings, start, onUpdate, SakuraRetryStage.INITIAL)
            pending += retry.isolatedIndexes
            if (retry.salvageGroups.isNotEmpty()) {
                val salvage = generateGroups(retry.salvageGroups, budgetedSettings, sourceTokens, stage = SakuraRetryStage.SALVAGE)
                for (result in salvage) {
                    val plan = evaluate(result, budgetedSettings, start, onUpdate, SakuraRetryStage.SALVAGE)
                    pending += plan.isolatedIndexes
                }
            }
        }
        recoverIsolatedFailures(sources, pending.toList(), budgetedSettings, onUpdate)
        return progress.results
    }

    private data class PreparedGroup(
        val group: SakuraContextGroup,
        val prompt: String,
        val generationBudget: SakuraGenerationBudget,
    )
    private data class GeneratedGroup(val prepared: PreparedGroup, val result: GenerationResult)

    private suspend fun generateGroups(
        groups: List<SakuraContextGroup>,
        settings: Settings,
        tokenCounts: MutableMap<String, Int>,
        stage: SakuraRetryStage,
    ): List<GeneratedGroup> {
        currentCoroutineContext().ensureActive()
        val prepared = holder.withEngineSession(modelKind, systemPrompt) {
            groups.map {
                val count = tokenCounts.getOrPut(it.joinedSource) { LlamaPromptMetrics.countTextTokens(it.joinedSource) }
                val group = it
                PreparedGroup(
                    group, buildUserPrompt(group.joinedSource, settings),
                    SakuraGenerationBudgetPolicy.decide(settings.localLlmMaxNewTokens, count, lineCount = group.sourceLines.size),
                )
            }
        }
        val mode = if (stage == SakuraRetryStage.INITIAL) "sakura-context-batch" else "sakura-context-salvage"
        val requests = prepared.map { group ->
            UncachedGenerationRequest(
                userPrompt = group.prompt,
                sourceForLog = group.group.joinedSource,
                mode = mode,
                predictLength = group.generationBudget.effectiveMaxNewTokens,
                maxOutputLines = group.group.sourceLines.size,
            )
        }
        val generated = generateUncachedBatchResults(requests, settings, markLimitAsInvalid = true)
        return prepared.mapIndexed { index, group ->
            currentCoroutineContext().ensureActive()
            val result = generated?.getOrNull(index) ?: generateUncachedResult(
                group.prompt, group.group.joinedSource, settings, mode, group.generationBudget.effectiveMaxNewTokens,
            )
            GeneratedGroup(group, result)
        }
    }

    private fun evaluate(
        generated: GeneratedGroup,
        settings: Settings,
        started: Long,
        onUpdate: (BatchTranslationUpdate) -> Unit,
        stage: SakuraRetryStage,
    ): SakuraRetryPlan {
        val prepared = generated.prepared
        val group = prepared.group
        val result = generated.result
        val validation = SakuraOutputPolicy.validateGroup(
            group.sourceLines, result.text, result.hitTokenLimit, forbidden(prepared.prompt),
        )
        val lines = validation.lines
        if (lines == null) {
            val message = SakuraFailureLogPolicy.groupFailure(
                group.startIndex, group.sourceLines.size, result.text.orEmpty().lineSequence().count(String::isNotBlank),
                result.text.orEmpty().length, result.outputPieces, prepared.generationBudget.effectiveMaxNewTokens,
                validation.rejectionReason, stage, settings.retryFailedTranslation,
            )
            logRepository.warn(LogRepository.Category.TRANSLATE, message)
            return SakuraRetryPlanPolicy.structuralFailure(group, stage, settings.retryFailedTranslation)
        }
        val rejected = linkedMapOf<Int, SakuraOutputRejectionReason?>()
        lines.forEachIndexed { local, line ->
            if (!line.accepted) rejected[local] = line.rejectionReason
            if (line.accepted || line.retryable && !settings.retryFailedTranslation) {
                onUpdate(BatchTranslationUpdate(group.startIndex + local, line.text, SystemClock.elapsedRealtime() - started))
            }
        }
        if (rejected.isNotEmpty()) {
            val indexes = rejected.keys.toList()
            Timber.tag(TAG).d("context lines preserved: %d/%d", lines.size - rejected.size, lines.size)
            logRepository.warn(LogRepository.Category.TRANSLATE, SakuraFailureLogPolicy.lineFailures(
                group.startIndex, lines.size, indexes, rejected, stage, settings.retryFailedTranslation,
            ))
            return SakuraRetryPlanPolicy.rejectedLines(group, indexes, settings.retryFailedTranslation)
        }
        return SakuraRetryPlan()
    }

    private suspend fun recoverIsolatedFailures(
        sources: List<String>,
        pendingIndexes: List<Int>,
        settings: Settings,
        onUpdate: (BatchTranslationUpdate) -> Unit,
    ) {
        if (pendingIndexes.isEmpty()) return
        val pending = pendingIndexes.map(sources::get)
        super.translateBatchIncremental(pending, settings.copy(retryFailedTranslation = false)) { update ->
            pendingIndexes.getOrNull(update.index)?.let { index -> onUpdate(update.copy(index = index)) }
        }
    }

    private companion object {
        const val TAG = "SakuraContextBatch"
        const val CONTEXT_HEADROOM_TOKENS = 64
        const val MINIMUM_PROMPT_TOKEN_BUDGET = 64
    }
}
