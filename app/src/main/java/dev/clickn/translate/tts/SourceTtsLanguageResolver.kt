package dev.clickn.translate.tts

import dev.clickn.translate.ocr.OcrTextLanguageIdentifier
import javax.inject.Inject
import javax.inject.Singleton

data class TtsLanguageEvidence(val text: String, val language: String?)

internal object SourceTtsLanguagePolicy {
    private fun language(tag: String?): String? = tag?.trim()?.replace('_', '-')?.takeUnless {
        it.isEmpty() || it.equals("auto", ignoreCase = true) || it.equals("und", ignoreCase = true)
    }

    fun reusedLanguage(text: String, evidence: List<TtsLanguageEvidence>): String? {
        val spoken = text.filterNot(Char::isWhitespace)
        if (spoken.isEmpty()) return null
        var cursor = 0
        var agreedLanguage: String? = null
        for (block in evidence) {
            val fragment = block.text.filterNot(Char::isWhitespace)
            if (fragment.isEmpty() || fragment !in spoken) continue
            if (!spoken.startsWith(fragment, cursor)) return null
            val tag = language(block.language) ?: return null
            if (agreedLanguage != null && agreedLanguage != tag) return null
            agreedLanguage = tag
            cursor += fragment.length
        }
        return agreedLanguage.takeIf { cursor == spoken.length }
    }

    suspend fun resolve(
        text: String,
        evidence: List<TtsLanguageEvidence>,
        fallback: String,
        identify: suspend (String) -> String?,
    ): String = reusedLanguage(text, evidence) ?: language(identify(text)) ?: resolvedSpokenTtsLanguageTag(text, fallback)
}

@Singleton
class SourceTtsLanguageResolver @Inject constructor(private val identifier: OcrTextLanguageIdentifier) {
    suspend fun resolve(text: String, evidence: List<TtsLanguageEvidence>, fallback: String): String =
        SourceTtsLanguagePolicy.resolve(text, evidence, fallback, identifier::identify)
}
