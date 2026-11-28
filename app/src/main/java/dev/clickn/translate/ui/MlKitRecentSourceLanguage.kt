package dev.clickn.translate.ui

import dev.clickn.translate.data.Languages
import dev.clickn.translate.translate.MlKitLanguagePolicy

internal val DEFAULT_ML_KIT_RECENT_SOURCE_LANGUAGES = listOf("en", "zh-CN", "ja", "ko")

private fun modelFor(tag: String): String? =
    if (MlKitLanguagePolicy.isSupportedLanguageTag(tag)) MlKitLanguagePolicy.resolveTarget(tag) else null

// Several picker choices can use one download. Keep the order of the language catalog.
private val pickerModels by lazy {
    Languages.ALL.mapNotNull { option -> modelFor(option.code)?.let { option.code to it } }
}

internal fun mlKitRecentSourceLanguages(stored: List<String>, selected: String? = null): List<String> {
    val ordered = sequenceOf(selected).filterNotNull() + stored.asSequence() + DEFAULT_ML_KIT_RECENT_SOURCE_LANGUAGES.asSequence()
    val seenModels = mutableSetOf<String>()
    return ordered.filter { tag -> modelFor(tag)?.let(seenModels::add) == true }
        .take(DEFAULT_ML_KIT_RECENT_SOURCE_LANGUAGES.size)
        .toList()
}

internal fun mlKitDownloadedPickerLanguageCodes(downloadedLanguageTags: Set<String>): List<String> {
    if (downloadedLanguageTags.isEmpty()) return emptyList()
    val installed = downloadedLanguageTags.mapNotNullTo(mutableSetOf(), ::modelFor)
    return pickerModels.mapNotNull { (code, model) -> code.takeIf { model in installed } }
}

internal fun mlKitLanguageTagsMatch(first: String, second: String): Boolean =
    modelFor(first)?.let { it == modelFor(second) } == true
