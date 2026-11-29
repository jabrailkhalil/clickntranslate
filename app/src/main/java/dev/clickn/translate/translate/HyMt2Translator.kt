package dev.clickn.translate.translate

import dev.clickn.translate.data.Settings
import dev.clickn.translate.llm.LlamaEngineHolder
import dev.clickn.translate.llm.LlmModelKind
import dev.clickn.translate.util.RuntimePerformanceDiagnostics
import javax.inject.Inject
import javax.inject.Singleton

@Singleton
class HyMt2Translator @Inject constructor(
    holder: LlamaEngineHolder,
    cache: TranslationCache,
    performanceDiagnostics: RuntimePerformanceDiagnostics,
) : LocalLlamaTranslator(holder, cache, performanceDiagnostics) {
    override val modelKind = LlmModelKind.HY_MT2_1_8B_Q4_K_M
    override val systemPrompt: String? = null

    // Do not expose generated tokens until the model's context-echo checks pass.
    override val bufferGeneratedOutputUntilValidated: Boolean = true
    override val markNativeBatchLineLimitAsInvalid: Boolean = true

    override suspend fun translateBatchIncremental(
        sources: List<String>,
        settings: Settings,
        onUpdate: (BatchTranslationUpdate) -> Unit,
    ): List<String?> {
        val batchSettings = trimContinuousHistoryForPrompts(sources, settings)
        return super.translateBatchIncremental(sources, batchSettings, onUpdate)
    }

    override fun buildUserPrompt(source: String, settings: Settings): String =
        HyMt2PromptPolicy.build(source, settings.targetLang, context = settings.runtimeTranslationPromptContext)

    override fun runtimePrompt(basePrompt: String, settings: Settings): String = basePrompt

    override fun outputRecoveryPrompt(
        source: String, rejectedUserPrompt: String, settings: Settings, rejection: GeneratedOutputValidation.Invalid,
    ): String? = if (HyMt2PromptPolicy.isBackgroundPrompt(rejectedUserPrompt)) {
        HyMt2PromptPolicy.buildWithoutBackground(source, settings.targetLang, context = settings.runtimeTranslationPromptContext)
    } else {
        null
    }

    override fun nativeBatchMaxOutputLines(source: String, userPrompt: String, settings: Settings): Int =
        HyMt2GenerationBoundaryPolicy.maxOutputLines(source, HyMt2PromptPolicy.isBackgroundPrompt(userPrompt))

    override fun normalizeGeneratedOutput(source: String, output: String, userPrompt: String, settings: Settings): String =
        HyMt2OutputPolicy.normalizeHarmlessSingleItemPrefix(source, output, HyMt2PromptPolicy.isBackgroundPrompt(userPrompt))

    override fun outputValidation(
        source: String, output: String, userPrompt: String, settings: Settings,
    ): GeneratedOutputValidation {
        val verdict = HyMt2OutputPolicy.inspect(source, output, HyMt2PromptPolicy.isBackgroundPrompt(userPrompt))
        if (verdict is HyMt2OutputPolicy.Decision.Reject) {
            return GeneratedOutputValidation.Rejected("HY_MT2_CONTEXT_BLEED:${verdict.reason.name}")
        }
        return GeneratedOutputValidation.Accepted
    }

    internal companion object {
        fun normalizeTargetLang(targetLang: String): String = HyMt2PromptPolicy.normalizeTargetLang(targetLang)
    }
}
