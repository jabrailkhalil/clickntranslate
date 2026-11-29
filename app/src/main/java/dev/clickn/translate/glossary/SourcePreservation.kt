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
) {
    companion object {
        fun from(blocks: List<TextBlock>, matched: Set<Int>): SourcePreservationPlan {
            val positions = blocks.indices.filterNot(matched::contains)
            val visible = if (matched.isEmpty()) blocks else positions.map(blocks::get)
            return SourcePreservationPlan(visible, positions, matched)
        }
    }
}

internal object SourcePreservationMatcher {
    private const val edges = "。！？!?…「」『』（）()[]【】〈〉《》"

    fun normalize(value: String, caseSensitive: Boolean): String {
        val nfc = Normalizer.normalize(value, Normalizer.Form.NFC)
        val compact = buildString(nfc.length) {
            for (c in nfc) if (!c.isWhitespace()) append(c)
        }
        val text = compact.trim { edges.indexOf(it) >= 0 }
        return if (caseSensitive) text else text.lowercase(Locale.ROOT)
    }

    fun preservedIndexes(
        sources: List<String>,
        sourceLang: String,
        packageName: String?,
        terms: List<GlossaryTermEntity>,
        preservationEnabled: Boolean = true,
    ): Set<Int> {
        if (!preservationEnabled || terms.isEmpty() || sources.isEmpty()) return emptySet()
        val language = sourceLang.trim()
        val family = language.substringBefore('-')
        val allLanguages = language.equals("auto", true)
        val candidates = terms.asSequence().filter { term ->
            val lang = term.sourceLang.trim()
            term.enabled && term.category == GlossaryTermCategory.PRESERVE_SOURCE &&
                (term.scopePackage.isEmpty() || term.scopePackage == packageName) &&
                (allLanguages || lang.equals("auto", true) || lang.substringBefore('-').equals(family, true))
        }.iterator()
        if (!candidates.hasNext()) return emptySet()

        // Index the visible blocks. Many dictionary terms can refer to the same word on screen.
        val tokens = sources.map { normalize(it, caseSensitive = true) }
        val exact by lazy(LazyThreadSafetyMode.NONE) { tokens.indices.groupBy(tokens::get) }
        val folded by lazy(LazyThreadSafetyMode.NONE) { tokens.indices.groupBy { tokens[it].lowercase(Locale.ROOT) } }
        val hits = BooleanArray(tokens.size)
        var unclaimed = hits.size
        while (unclaimed > 0 && candidates.hasNext()) {
            val term = candidates.next()
            val index = if (term.caseSensitive) exact else folded
            val word = normalize(term.sourceTerm, term.caseSensitive)
            for (position in index[word].orEmpty()) {
                if (!hits[position]) {
                    hits[position] = true
                    unclaimed--
                }
            }
        }
        return hits.indices.filterTo(linkedSetOf()) { hits[it] }
    }
}

@Singleton
class SourcePreservationService @Inject constructor(
    private val repository: TranslationGlossaryRepository,
    private val foregroundAppResolver: ForegroundAppResolver,
) {
    internal suspend fun plan(blocks: List<TextBlock>, settings: Settings): SourcePreservationPlan {
        val canFilter = blocks.isNotEmpty() && settings.sourcePreservationEnabled
        val matches = if (canFilter) matchesForCapture(blocks, settings) else emptySet()
        return SourcePreservationPlan.from(blocks, matches)
    }

    private suspend fun matchesForCapture(blocks: List<TextBlock>, settings: Settings): Set<Int> =
        try {
            val owner = settings.runtimeTranslationScopePackage
                ?: foregroundAppResolver.resolve(settings.foregroundAppDetectionMode)?.packageName
            SourcePreservationMatcher.preservedIndexes(
                blocks.map { it.text }, settings.sourceLang, owner?.takeUnless(String::isBlank),
                repository.preservationTerms(settings.mangaSoundEffectsEnabled),
            )
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (failure: Throwable) {
            Timber.w(failure, "Unable to read source preservation rules for this capture")
            emptySet()
        }
}
