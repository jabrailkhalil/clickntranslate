package dev.clickn.translate.data

internal fun translationLanguageCodesConflict(sourceLang: String, targetLang: String): Boolean {
    val source = sourceLang.trim()
    return source.isNotEmpty() && source.equals(targetLang.trim(), ignoreCase = true)
}

private fun String.isExplicitLanguage() = isNotEmpty() && !equals("auto", ignoreCase = true)

internal fun swappedTranslationLanguagePair(sourceLang: String, targetLang: String): Pair<String, String>? {
    val from = sourceLang.trim()
    val to = targetLang.trim()
    if (from.isExplicitLanguage() && to.isExplicitLanguage() && !from.equals(to, ignoreCase = true)) {
        return to to from
    }
    return null
}
