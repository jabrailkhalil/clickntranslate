package dev.clickn.translate.translate

import dev.clickn.translate.data.TranslatorEngine

internal enum class TranslationPromptContextStrategy {
    GENERIC_STRUCTURED, HY_MT2_OFFICIAL, SAKURA_OFFICIAL, NONE,
}

/** Context is opt-in. Providers without a supported prompt protocol receive only the selection. */
internal object TranslationPromptContextPolicy {
    private val strategies = mapOf(
        TranslatorEngine.OPENAI to TranslationPromptContextStrategy.GENERIC_STRUCTURED,
        TranslatorEngine.ANTHROPIC to TranslationPromptContextStrategy.GENERIC_STRUCTURED,
        TranslatorEngine.LOCAL_SAKURA to TranslationPromptContextStrategy.SAKURA_OFFICIAL,
        TranslatorEngine.LOCAL_HY_MT2 to TranslationPromptContextStrategy.HY_MT2_OFFICIAL,
    )

    fun strategyFor(engine: TranslatorEngine) = strategies[engine] ?: TranslationPromptContextStrategy.NONE
    fun supportsContext(engine: TranslatorEngine) = strategies.containsKey(engine)
    fun usesGenericRuntimeText(engine: TranslatorEngine) = strategies[engine] == TranslationPromptContextStrategy.GENERIC_STRUCTURED
}
