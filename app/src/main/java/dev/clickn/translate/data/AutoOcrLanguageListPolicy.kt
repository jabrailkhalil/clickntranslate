package dev.clickn.translate.data

object AutoOcrLanguageListPolicy {
    private val defaults = setOf("en", "zh", "ja", "ko")
    private val catalogKeys by lazy { Languages.ALL.mapTo(HashSet()) { AutoOcrSettings.languageKey(it.code) } }

    fun isDefault(code: String) = AutoOcrSettings.languageKey(code) in defaults

    private fun rows(settings: AutoOcrSettings, catalog: List<Language>, selected: Boolean): List<Language> {
        val configured = settings.additionalLanguages.mapTo(defaults.toMutableSet(), AutoOcrSettings::languageKey)
        val seen = HashSet<String>()
        return catalog.filter { language ->
            val key = AutoOcrSettings.languageKey(language.code)
            key.isNotEmpty() && key != "auto" && key != "und" &&
                (key in configured) == selected && seen.add(key)
        }
    }

    fun visible(settings: AutoOcrSettings, languages: List<Language> = Languages.ALL): List<Language> =
        rows(settings, languages, selected = true)

    fun addable(settings: AutoOcrSettings, languages: List<Language> = Languages.ALL): List<Language> =
        rows(settings, languages, selected = false)

    fun add(settings: AutoOcrSettings, language: String): AutoOcrSettings {
        val key = AutoOcrSettings.languageKey(language)
        if (key in defaults || key == "auto" || key == "und" || key !in catalogKeys) return settings
        if (settings.additionalLanguages.any { AutoOcrSettings.languageKey(it) == key }) return settings
        return settings.copy(additionalLanguages = settings.additionalLanguages + key).normalized()
    }

    fun remove(settings: AutoOcrSettings, language: String): AutoOcrSettings {
        val key = AutoOcrSettings.languageKey(language)
        if (key in defaults) return settings
        val retained = settings.additionalLanguages.filterNot { AutoOcrSettings.languageKey(it) == key }
        if (retained.size == settings.additionalLanguages.size) return settings
        return settings.copy(
            routes = settings.routes.filterKeys { AutoOcrSettings.languageKey(it) != key },
            additionalLanguages = retained,
        ).normalized()
    }
}
