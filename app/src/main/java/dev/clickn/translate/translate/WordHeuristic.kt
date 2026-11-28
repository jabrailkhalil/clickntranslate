package dev.clickn.translate.translate

import dev.clickn.translate.data.TranslatorEngine

object WordHeuristic {
    private const val OCR_BOUNDARIES = "!\"'(),./:;<>?[\\]{}|~«»‘’“”•…、。〈〉《》「」『』【】！（），：；？\u0060"
    private const val SENTENCE_MARKS = ".;!?。；！？"

    fun isWord(text: String, sourceLang: String): Boolean = dictionaryTermOrNull(text, sourceLang) != null

    fun structuredDictionaryTermOrNull(
        text: String,
        sourceLang: String,
        translatorEngine: TranslatorEngine,
    ): String? = if (supportsDictionary(translatorEngine)) dictionaryTermOrNull(text, sourceLang) else null

    fun manuallySelectedDictionaryTermOrNull(
        text: String,
        sourceLang: String,
        translatorEngine: TranslatorEngine,
    ): String? = if (supportsDictionary(translatorEngine)) term(text, sourceLang, manual = true) else null

    fun dictionaryTermOrNull(text: String, sourceLang: String): String? = term(text, sourceLang, manual = false)

    private fun supportsDictionary(engine: TranslatorEngine): Boolean =
        engine == TranslatorEngine.OPENAI || engine == TranslatorEngine.ANTHROPIC

    private fun Char.isBoundary(): Boolean = isWhitespace() || this in OCR_BOUNDARIES

    private fun Char.isCjk(): Boolean = when (code) {
        in 0x1100..0x11ff, in 0x3000..0x30ff, in 0x3130..0x318f,
        in 0x3400..0x4dbf, in 0x4e00..0x9fff, in 0xac00..0xd7af -> true
        else -> false
    }

    private fun term(text: String, sourceLang: String, manual: Boolean): String? {
        val line = text.trim()
        if (line.any { it == '\n' || it == '\r' }) return null
        val candidate = line.trim { it.isBoundary() }
        if (candidate.isEmpty()) return null
        val compact = when {
            sourceLang.startsWith("zh", ignoreCase = true) -> true
            sourceLang.equals("ja", true) || sourceLang.equals("ko", true) -> true
            sourceLang.equals("auto", true) -> candidate.all { it.isBoundary() || it.isCjk() }
            else -> false
        }
        if (compact) {
            val limit = if (manual) 12 else 4
            val term = StringBuilder(limit)
            for (c in candidate) {
                if (!c.isBoundary()) {
                    if (term.length == limit) return null
                    term.append(c)
                }
            }
            return term.toString()
        }

        val wordLimit = if (manual) 5 else 2
        val result = StringBuilder()
        var words = 0
        var letters = 0
        for (c in candidate) {
            if (c == ' ' || c == '\t' || c == '\u000B' || c == '\u000C') {
                letters = 0
                continue
            }
            if (c in SENTENCE_MARKS || ++letters > 32) return null
            if (letters == 1) {
                if (++words > wordLimit) return null
                if (result.isNotEmpty()) result.append(' ')
            }
            result.append(c)
            if (result.length > 80) return null
        }
        return result.toString()
    }
}
