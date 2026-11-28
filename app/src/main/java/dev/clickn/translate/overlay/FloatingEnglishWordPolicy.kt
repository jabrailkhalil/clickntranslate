package dev.clickn.translate.overlay

import dev.clickn.translate.translate.WordResult
import java.text.BreakIterator
import java.util.Locale

internal data class FloatingEnglishWordHit(val word: String, val start: Int, val end: Int)
internal data class FloatingWordPreviewContent(val word: String, val lines: List<String>)
internal data class FloatingWordDetailsContent(val translation: String?, val wordResult: WordResult?, val loading: Boolean)

private fun Char.isEnglishLetter() = this in 'A'..'Z' || this in 'a'..'z'
private fun Char.joinsEnglishWord() = this in "'’-‐‑"

internal fun floatingEnglishWordAt(text: CharSequence, offset: Int): FloatingEnglishWordHit? {
    if (offset !in text.indices || !text[offset].isEnglishLetter()) return null
    val source = text.toString()
    val boundaries = BreakIterator.getWordInstance(Locale.ENGLISH).apply { setText(source) }
    var first = boundaries.preceding(offset + 1)
    var limit = boundaries.following(offset)

    // Some typographic joiners have their own word boundary on Android and on the JVM.
    while (first >= 2 && source[first - 1].joinsEnglishWord() && source[first - 2].isEnglishLetter()) {
        first = boundaries.preceding(first - 1)
    }
    while (limit < source.lastIndex && source[limit].joinsEnglishWord() && source[limit + 1].isEnglishLetter()) {
        limit = boundaries.following(limit + 1)
    }
    for (i in first until limit) {
        val ch = source[i]
        if (ch.isEnglishLetter()) continue
        if (!ch.joinsEnglishWord() || i == first || i + 1 == limit ||
            !source[i - 1].isEnglishLetter() || !source[i + 1].isEnglishLetter()
        ) return null
    }
    return FloatingEnglishWordHit(source.substring(first, limit), first, limit)
}

internal fun WordResult.compactSenseLines(): List<String> {
    val senses = effectiveSenses()
    if (senses.isNotEmpty()) return senses.map { sense ->
        buildString {
            if (sense.partOfSpeech.isNotEmpty()) append(sense.partOfSpeech).append(' ')
            sense.definitions.forEachIndexed { index, meaning ->
                if (index > 0) append('；')
                append(meaning)
                if (index == 0 && sense.formNote.isNotEmpty()) append('（').append(sense.formNote).append('）')
            }
        }
    }

    return buildList {
        val meanings = definitions.joinToString("；")
        if (meanings.isNotBlank()) add(meanings)
        val labels = pos.joinToString(" / ")
        if (labels.isNotBlank()) add("词性：$labels")
        fallbackTranslation?.trim()?.takeIf(String::isNotEmpty)?.let(::add)
    }
}

internal fun floatingWordPreviewContent(
    word: String,
    translation: String?,
    wordResult: WordResult?,
    loading: Boolean,
    failed: Boolean,
    loadingLabel: String,
    failedLabel: String,
    notFoundLabel: String,
): FloatingWordPreviewContent {
    if (loading) return FloatingWordPreviewContent(word, listOf(loadingLabel))
    val lines = wordResult?.compactSenseLines().orEmpty().ifEmpty {
        val fallback = translation?.trim()?.takeIf(String::isNotEmpty)
        listOf(fallback ?: if (failed) failedLabel else notFoundLabel)
    }
    return FloatingWordPreviewContent(word, lines)
}

internal fun shouldShowFloatingWordDetailsAction(loading: Boolean, hasDetails: Boolean) = hasDetails && !loading

internal fun floatingWordDetailsContent(
    completed: Boolean,
    wordResult: WordResult?,
    failed: Boolean,
    failedLabel: String,
    notFoundLabel: String,
): FloatingWordDetailsContent {
    if (!completed) return FloatingWordDetailsContent(null, null, loading = true)
    if (wordResult != null && !wordResult.isEmpty()) return FloatingWordDetailsContent(null, wordResult, loading = false)

    val text = wordResult?.fallbackTranslation?.trim()?.takeIf(String::isNotEmpty)
        ?: if (failed) failedLabel else notFoundLabel
    return FloatingWordDetailsContent(text, null, loading = false)
}
