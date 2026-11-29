package dev.clickn.translate.translate

internal enum class LocalLlmPrewarmDecision {
    PREWARM, SKIP_NON_LOCAL_OR_FALLBACK, SKIP_MODEL_NOT_INSTALLED
}

internal data class LocalLlmPrewarmResult(
    val decision: LocalLlmPrewarmDecision,
    val modelKind: String? = null,
)

internal object LocalLlmPrewarmPolicy {
    fun decide(routedToLocalModel: Boolean, modelInstalled: Boolean): LocalLlmPrewarmDecision {
        if (!routedToLocalModel) return LocalLlmPrewarmDecision.SKIP_NON_LOCAL_OR_FALLBACK
        return if (modelInstalled) LocalLlmPrewarmDecision.PREWARM
        else LocalLlmPrewarmDecision.SKIP_MODEL_NOT_INSTALLED
    }
}
