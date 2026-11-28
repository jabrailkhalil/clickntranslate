package dev.clickn.translate.translate

/** Keep numeric UI labels exactly as displayed, including grouping marks, signs and currency. */
internal fun shouldPassthroughNumericTranslation(source: String): Boolean {
    var hasNumericValue = false
    var offset = 0
    while (offset < source.length) {
        val symbol = source.codePointAt(offset)
        offset += Character.charCount(symbol)
        when (Character.getType(symbol)) {
            in Character.DECIMAL_DIGIT_NUMBER.toInt()..Character.OTHER_NUMBER.toInt() -> hasNumericValue = true
            in Character.NON_SPACING_MARK.toInt()..Character.COMBINING_SPACING_MARK.toInt(),
            in Character.DASH_PUNCTUATION.toInt()..Character.FINAL_QUOTE_PUNCTUATION.toInt(),
            in Character.SPACE_SEPARATOR.toInt()..Character.PARAGRAPH_SEPARATOR.toInt(),
            Character.FORMAT.toInt() -> Unit
            else -> if (!Character.isWhitespace(symbol)) return false
        }
    }
    return hasNumericValue
}

internal data class TranslationPassthroughBatchPlan(
    val sourceCount: Int,
    val translatableIndexes: List<Int>,
    val translatableSources: List<String>,
    val passthroughUpdates: List<BatchTranslationUpdate>,
) {
    fun originalIndexFor(translatableIndex: Int) = translatableIndexes.getOrNull(translatableIndex)

    fun merge(translated: List<String?>): List<String?> = MutableList<String?>(sourceCount) { null }.also { out ->
        for (update in passthroughUpdates) out[update.index] = update.text
        for (i in 0 until minOf(translated.size, translatableIndexes.size)) out[translatableIndexes[i]] = translated[i]
    }
}

internal fun planNumericTranslationPassthrough(sources: List<String>): TranslationPassthroughBatchPlan {
    val indexes = ArrayList<Int>()
    val inputs = ArrayList<String>()
    val resolved = ArrayList<BatchTranslationUpdate>()
    for ((index, source) in sources.withIndex()) {
        if (shouldPassthroughNumericTranslation(source)) {
            resolved.add(BatchTranslationUpdate(index, source, elapsedMs = 0L))
        } else {
            indexes.add(index)
            inputs.add(source)
        }
    }
    return TranslationPassthroughBatchPlan(sources.size, indexes, inputs, resolved)
}
