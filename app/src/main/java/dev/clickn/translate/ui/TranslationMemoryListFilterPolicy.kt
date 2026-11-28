package dev.clickn.translate.ui

import dev.clickn.translate.translate.TranslationMemoryEntity
import java.util.Locale

/** A search word can match any displayed field; different words may match different fields. */
internal class LibrarySearch(query: String) {
    private val words = wordPattern.findAll(query.trim().lowercase(Locale.ROOT))
        .map { it.value }.toList()
    val isEmpty get() = words.isEmpty()

    fun matches(vararg fields: String): Boolean {
        if (words.size == 1) {
            val word = words[0]
            return fields.any { word in it.lowercase(Locale.ROOT) }
        }
        val searchable = fields.map { it.lowercase(Locale.ROOT) }
        return words.all { word -> searchable.any { word in it } }
    }

    private companion object {
        val wordPattern = Regex("\\S+")
    }
}

internal object TranslationMemoryListFilterPolicy {
    fun filter(entries: List<TranslationMemoryEntity>, query: String): List<TranslationMemoryEntity> {
        val search = LibrarySearch(query)
        if (search.isEmpty) return entries

        return entries.filter { row ->
            search.matches(
                row.observedSource, row.correctedSource, row.correctedTranslation,
                row.appLabel, row.scopePackage, row.sourceLang, row.targetLang,
            )
        }
    }
}
