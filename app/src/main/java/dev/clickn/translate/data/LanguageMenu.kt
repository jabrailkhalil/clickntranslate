package dev.clickn.translate.data

import android.content.Context
import java.text.Collator
import java.util.Locale

internal data class LanguageChoice(val language: Language, val label: String, val nativeName: String) {
    val code get() = language.code
}

internal fun localizedLanguageOrder(choices: List<LanguageChoice>, locale: Locale): List<LanguageChoice> {
    val collator = Collator.getInstance(locale)
    return choices.sortedWith(compareBy<LanguageChoice> { it.code != Languages.AUTO.code }
        .thenBy(collator) { it.label }.thenBy { it.code })
}

internal fun matchingLanguages(options: List<LanguageChoice>, query: String): List<LanguageChoice> {
    val term = query.trim()
    if (term.isEmpty()) return options
    val matches = options.filter { it.label.contains(term, true) || it.nativeName.contains(term, true) ||
        it.code.contains(term, true) }
    return matches.sortedBy { !it.code.equals(term, true) }
}

internal fun prioritizeLanguages(matches: List<Language>, priorities: List<String>): List<Language> {
    val byCode = matches.associateBy { it.code.lowercase(Locale.ROOT) }
    val first = (listOf(Languages.AUTO.code) + priorities).mapNotNull { byCode[it.trim().lowercase(Locale.ROOT)] }
    return (first + matches).distinctBy { it.code }
}

/** Sorted once per display language. Cached entries contain no Activity or Resources references. */
internal object LanguageMenu {
    private var localeTags: String? = null
    private var entries: List<LanguageChoice> = emptyList()

    @Synchronized fun choices(context: Context): List<LanguageChoice> {
        val locales = context.resources.configuration.locales
        val tags = locales.toLanguageTags()
        if (tags != localeTags) {
            entries = localizedLanguageOrder(Languages.ALL.map { language ->
                val locale = Locale.forLanguageTag(language.code)
                val native = if (language == Languages.AUTO) "" else locale.getDisplayName(locale)
                LanguageChoice(language, context.getString(language.nameRes), native)
            }, locales[0])
            localeTags = tags
        }
        return entries
    }
}

internal object RecentLanguageChoices {
    private const val LIMIT = 3
    private fun prefs(context: Context) = context.getSharedPreferences("language_picker", Context.MODE_PRIVATE)
    private fun key(source: Boolean) = if (source) "source" else "target"
    fun read(context: Context, source: Boolean): List<String> =
        prefs(context).getString(key(source), "").orEmpty().split(',').filter { it.isNotEmpty() }.take(LIMIT)

    @Synchronized fun record(context: Context, source: Boolean, code: String) {
        if (code == Languages.AUTO.code) return
        val next = (listOf(code) + read(context, source)).distinct().take(LIMIT)
        prefs(context).edit().putString(key(source), next.joinToString(",")).apply()
    }
}
