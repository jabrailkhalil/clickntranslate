package dev.clickn.translate.llm

internal data class LocalLlmSamplingConfig(
    val temperature: Float,
    val topP: Float,
    val topK: Int,
    val repeatPenalty: Float,
    val frequencyPenalty: Float,
)

internal object LocalLlmSamplingPolicy {
    const val TEMPERATURE_ENV = "CLICKTRANSLATE_SAMPLER_TEMPERATURE"
    const val TOP_P_ENV = "CLICKTRANSLATE_SAMPLER_TOP_P"
    const val TOP_K_ENV = "CLICKTRANSLATE_SAMPLER_TOP_K"
    const val REPEAT_PENALTY_ENV = "CLICKTRANSLATE_SAMPLER_REPEAT_PENALTY"
    const val FREQUENCY_PENALTY_ENV = "CLICKTRANSLATE_SAMPLER_FREQUENCY_PENALTY"

    private val sakura = LocalLlmSamplingConfig(
        temperature = 0.1f, topP = 0.3f, topK = 40, repeatPenalty = 1f, frequencyPenalty = 0.1f,
    )
    private val hyMt2 = LocalLlmSamplingConfig(
        temperature = 0.7f, topP = 0.6f, topK = 20, repeatPenalty = 1.05f, frequencyPenalty = 0f,
    )
    fun forModel(kind: LlmModelKind) = when (kind) {
        LlmModelKind.HY_MT2_1_8B_Q4_K_M -> hyMt2
        LlmModelKind.SAKURA_1_5B_Q4 -> sakura
    }

    private val environments = LlmModelKind.entries.associateWith { kind ->
        with(forModel(kind)) {
            java.util.Collections.unmodifiableMap(mapOf(
                TEMPERATURE_ENV to temperature.toString(), TOP_P_ENV to topP.toString(),
                TOP_K_ENV to topK.toString(), REPEAT_PENALTY_ENV to repeatPenalty.toString(),
                FREQUENCY_PENALTY_ENV to frequencyPenalty.toString(),
            ))
        }
    }
    fun nativeEnvironment(kind: LlmModelKind): Map<String, String> = environments.getValue(kind)
}
