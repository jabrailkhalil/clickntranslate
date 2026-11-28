package dev.clickn.translate.llm

import dev.clickn.translate.util.CpuThreadPolicy

internal data class LocalLlmThreadConfig(val generationThreads: Int, val promptThreads: Int)

internal object LocalLlmThreadPolicy {
    const val GENERATION_THREADS_ENV = "CLICKTRANSLATE_GENERATION_THREADS"
    const val PROMPT_THREADS_ENV = "CLICKTRANSLATE_PROMPT_THREADS"

    fun select(availableProcessors: Int, requestedGenerationThreads: Int): LocalLlmThreadConfig {
        val budget = CpuThreadPolicy.select(availableProcessors)
        return LocalLlmThreadConfig(requestedGenerationThreads.coerceIn(1, budget), budget)
    }

    fun nativeEnvironment(config: LocalLlmThreadConfig): Map<String, String> {
        val prompt = config.promptThreads.coerceIn(1, CpuThreadPolicy.MAX_INFERENCE_THREADS)
        val generation = config.generationThreads.coerceIn(1, prompt)
        return mapOf(GENERATION_THREADS_ENV to generation.toString(), PROMPT_THREADS_ENV to prompt.toString())
    }
}
