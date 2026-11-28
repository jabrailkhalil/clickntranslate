package dev.clickn.translate.ocr

internal fun <T> replaceAutoOcrRegions(
    original: List<T>,
    refined: List<T>,
    language: String,
    languageOf: (T) -> String?,
    overlaps: (T, T) -> Boolean,
): List<T> {
    if (refined.isEmpty()) return original
    val languages = original.map(languageOf)
    val covered = BooleanArray(original.size)
    val accepted = ArrayList<T>()
    val matches = ArrayList<Int>()

    for (candidate in refined) {
        matches.clear()
        var sameLanguage = languageOf(candidate) == language
        var crossesOtherLanguage = false
        for (index in original.indices) {
            if (!overlaps(original[index], candidate)) continue
            when (languages[index]) {
                null -> Unit
                language -> sameLanguage = true
                else -> { crossesOtherLanguage = true; break }
            }
            matches.add(index)
        }
        if (sameLanguage && !crossesOtherLanguage) {
            accepted.add(candidate)
            for (index in matches) covered[index] = true
        }
    }
    if (accepted.isEmpty()) return original
    return buildList {
        original.forEachIndexed { index, value -> if (!covered[index]) add(value) }
        addAll(accepted)
    }
}
