package dev.clickn.translate.ui

import dev.clickn.translate.glossary.GlossaryTermCategory
import dev.clickn.translate.glossary.GlossaryTermEntity

internal enum class GlossaryStatusFilter { ALL, ENABLED, DISABLED }

internal data class GlossaryListFilter(
    val query: String = "",
    val categories: Set<GlossaryTermCategory> = emptySet(),
    val status: GlossaryStatusFilter = GlossaryStatusFilter.ALL,
) {
    val isActive get() = query.isNotBlank() || categories.isNotEmpty() || status != GlossaryStatusFilter.ALL
}

internal object GlossaryListFilterPolicy {
    fun filter(
        terms: List<GlossaryTermEntity>,
        filter: GlossaryListFilter,
        categoryLabels: Map<GlossaryTermCategory, String>,
        globalScopeLabel: String,
    ): List<GlossaryTermEntity> {
        if (!filter.isActive) return terms
        val search = LibrarySearch(filter.query)
        return terms.filter { term ->
            val categories = filter.categories
            if (categories.isNotEmpty() && term.category !in categories) return@filter false
            when (filter.status) {
                GlossaryStatusFilter.ENABLED -> if (!term.enabled) return@filter false
                GlossaryStatusFilter.DISABLED -> if (term.enabled) return@filter false
                GlossaryStatusFilter.ALL -> Unit
            }
            search.isEmpty || search.matches(
                term.sourceTerm, term.targetTerm, term.category.name, categoryLabels[term.category].orEmpty(),
                term.scopePackage, if (term.scopePackage.isBlank()) globalScopeLabel else term.appLabel,
            )
        }
    }
}
