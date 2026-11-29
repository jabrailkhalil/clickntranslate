// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.glossary

import dev.clickn.translate.appcontext.ForegroundAppResolver
import dev.clickn.translate.data.Settings
import dev.clickn.translate.ocr.TextBlock
import java.text.Normalizer
import java.util.Locale
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.CancellationException
import timber.log.Timber

internal data class SourcePreservationPlan(
    val retainedBlocks: List<TextBlock>,
    val retainedIndexes: List<Int>,
    val preservedIndexes: Set<Int>,
)

internal object SourcePreservationMatcher {
    private val safeEdgePunctuation = setOf(
        '。', '！', '？', '!', '?', '…',
        '「', '」', '『', '』', '（', '）', '(', ')',
        '[', ']', '【', '】', '〈', '〉', '《', '》',
    )

    fun preservedIndexes(
        sources: List<String>,
        sourceLang: String,
        packageName: String?,
        terms: List<GlossaryTermEntity>,
        preservationEnabled: Boolean = true,
    ): Set<Int> {
        if (!preservationEnabled || sources.isEmpty()) return emptySet()
        val sensitive = HashSet<String>()
        val folded = HashSet<String>()
        for (term in terms) {
            if (!term.enabled || term.category != GlossaryTermCategory.PRESERVE_SOURCE) continue
            if (term.scopePackage.isNotEmpty() && term.scopePackage != packageName) continue
            if (!languageMatches(term.sourceLang, sourceLang)) continue
            val word = normalize(term.sourceTerm, term.caseSensitive)
            if (term.caseSensitive) sensitive += word else folded += word
        }
        if (sensitive.isEmpty() && folded.isEmpty()) return emptySet()
        return sources.indices.filterTo(linkedSetOf()) { i ->
            val source = normalize(sources[i], true)
            source in sensitive || (folded.isNotEmpty() && source.lowercase(Locale.ROOT) in folded)
        }
    }

    internal fun normalize(value: String, caseSensitive: Boolean): String {
        val normalized = Normalizer.normalize(value, Normalizer.Form.NFC)
            .filterNot(Char::isWhitespace)
            .trim { it in safeEdgePunctuation }
        return if (caseSensitive) normalized else normalized.lowercase(Locale.ROOT)
    }

    private fun languageMatches(termLanguage: String, requestedLanguage: String): Boolean {
        val requested = requestedLanguage.trim()
        if (requested.equals("auto", ignoreCase = true)) return true
        val term = termLanguage.trim()
        if (term.equals("auto", ignoreCase = true)) return true
        return term.equals(requested, ignoreCase = true) ||
            term.substringBefore('-').equals(requested.substringBefore('-'), ignoreCase = true)
    }
}

@Singleton
class SourcePreservationService @Inject constructor(
    private val repository: TranslationGlossaryRepository,
    private val foregroundAppResolver: ForegroundAppResolver,
) {
    internal suspend fun plan(blocks: List<TextBlock>, settings: Settings): SourcePreservationPlan {
        if (blocks.isEmpty()) return SourcePreservationPlan(emptyList(), emptyList(), emptySet())
        if (!settings.sourcePreservationEnabled) {
            return SourcePreservationPlan(blocks, blocks.indices.toList(), emptySet())
        }
        return try {
            val explicitScope = settings.runtimeTranslationScopePackage
            val packageName = explicitScope ?: foregroundAppResolver
                .resolve(settings.foregroundAppDetectionMode)
                ?.packageName
            val preserved = SourcePreservationMatcher.preservedIndexes(
                sources = blocks.map(TextBlock::text),
                sourceLang = settings.sourceLang,
                packageName = packageName?.takeIf(String::isNotBlank),
                terms = repository.preservationTerms(settings.mangaSoundEffectsEnabled),
                preservationEnabled = settings.sourcePreservationEnabled,
            )
            val retainedIndexes = blocks.indices.filterNot(preserved::contains)
            SourcePreservationPlan(
                retainedBlocks = retainedIndexes.map(blocks::get),
                retainedIndexes = retainedIndexes,
                preservedIndexes = preserved,
            )
        } catch (error: Throwable) {
            if (error is CancellationException) throw error
            Timber.w(error, "Source preservation lookup failed; translating all OCR blocks")
            SourcePreservationPlan(blocks, blocks.indices.toList(), emptySet())
        }
    }
}
