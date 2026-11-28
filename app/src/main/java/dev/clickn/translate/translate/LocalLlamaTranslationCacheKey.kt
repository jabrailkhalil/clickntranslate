package dev.clickn.translate.translate

import dev.clickn.translate.llm.LlmModelKind
import java.util.Locale

internal object LocalLlamaTranslationCacheKey {
    @JvmOverloads
    fun build(
        cache: TranslationCache,
        source: String,
        modelKind: LlmModelKind,
        sourceLang: String,
        targetLang: String,
        maxNewTokens: Int,
        systemPrompt: String?,
        userPrompt: String,
        installedModelFingerprint: String? = null,
    ): String = cache.key(
        source.trim(),
        fields(modelKind.name, installedModelFingerprint.orEmpty()),
        normalize(targetLang),
        promptFingerprint(sourceLang, targetLang, maxNewTokens, systemPrompt, userPrompt),
    )

    internal fun promptFingerprint(
        sourceLang: String,
        targetLang: String,
        maxNewTokens: Int,
        systemPrompt: String?,
        userPrompt: String,
    ): String = fields(normalize(sourceLang), normalize(targetLang), maxNewTokens.toString(), systemPrompt.orEmpty(), userPrompt)

    private fun normalize(language: String): String = language.trim().lowercase(Locale.ROOT)

    // A source or a system instruction can itself contain any separator.
    private fun fields(vararg values: String): String = buildString {
        for (value in values) append(value.length).append(':').append(value)
    }
}
