package dev.clickn.translate.translate

import android.graphics.Bitmap
import dev.clickn.translate.data.Settings
import dev.clickn.translate.ocr.TextBlock
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.cancel
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.flow.Flow
import java.util.Locale
import java.util.concurrent.atomic.AtomicIntegerArray

data class BatchTranslationUpdate(val index: Int, val text: String?, val elapsedMs: Long? = null)

enum class BatchPromptScope { ISOLATED_ITEMS, SHARED_PAGE }

/** Provider callbacks may arrive on different workers. Claim each source row exactly once. */
internal class BatchTranslationProgressState(size: Int) {
    private val delivered = AtomicIntegerArray(size.coerceAtLeast(0))
    fun accept(index: Int) = index in 0 until delivered.length() && delivered.compareAndSet(index, 0, 1)
    fun isEmitted(index: Int) = index in 0 until delivered.length() && delivered[index] != 0
    fun pendingIndexes(): List<Int> = (0 until delivered.length()).filterNot(::isEmitted)
}

interface Translator {
    suspend fun translate(source: String, settings: Settings): String?
    /** Each emission is the current cumulative translation. */
    fun translateStream(source: String, settings: Settings): Flow<String>

    val prefersBatch: Boolean get() = false
    val supportsStructuredContextBatch: Boolean get() = false
    val isEndToEnd: Boolean get() = false
    fun batchPromptScope(settings: Settings) = BatchPromptScope.ISOLATED_ITEMS
    fun handlesTranslationFailureRetry(settings: Settings): Boolean = false

    suspend fun translateBatch(sources: List<String>, settings: Settings): List<String?> = coroutineScope {
        val requests = sources.map {
            async {
                try {
                    translate(it, settings)
                } catch (stopped: CancellationException) {
                    this@coroutineScope.cancel(stopped)
                    throw stopped
                } catch (_: Exception) { null }
            }
        }
        requests.awaitAll()
    }

    /** An implementation may send live row updates. The default publishes aligned terminal results. */
    suspend fun translateBatchIncremental(
        sources: List<String>, settings: Settings, onUpdate: (BatchTranslationUpdate) -> Unit,
    ): List<String?> {
        val caller = currentCoroutineContext()
        caller.ensureActive()
        val start = System.nanoTime()
        val rows = translateBatch(sources, settings)
        val elapsedMs = (System.nanoTime() - start) / 1_000_000
        val aligned = if (rows.size == sources.size) rows else List(sources.size, rows::getOrNull)
        for (i in aligned.indices) {
            caller.ensureActive()
            onUpdate(BatchTranslationUpdate(i, aligned[i], elapsedMs))
        }
        caller.ensureActive()
        return aligned
    }

    suspend fun testConnection(settings: Settings) = TestResult(false, "testConnection not implemented")
    suspend fun ocrAndTranslate(bitmap: Bitmap, settings: Settings): List<Pair<TextBlock, String>> =
        throw NotImplementedError("ocrAndTranslate not supported by this translator")
    suspend fun translateWord(source: String, settings: Settings): WordResult? = null
    suspend fun translateWordCompact(source: String, settings: Settings): WordResult? = null
}

data class WordResult(
    val phonetic: String = "",
    val pos: List<String> = emptyList(),
    val definitions: List<String> = emptyList(),
    val inflections: List<String> = emptyList(),
    val synonyms: List<String> = emptyList(),
    val difficultyNotes: List<String> = emptyList(),
    val examples: List<ExamplePair> = emptyList(),
    val fallbackTranslation: String? = null,
    val lemma: String = "",
    val senses: List<WordSense> = emptyList(),
) {
    fun isEmpty(): Boolean = phonetic.isBlank() && senses.none { it.definitions.any(String::isNotBlank) } &&
        pos.isEmpty() && definitions.isEmpty() && inflections.isEmpty() &&
        synonyms.isEmpty() && difficultyNotes.isEmpty() && examples.isEmpty()

    fun effectiveDefinitions(): List<String> = senses.asSequence().mapNotNull(WordSense::normalizedOrNull)
        .flatMap { it.definitions.asSequence() }.toList().ifEmpty { definitions }

    fun effectivePartsOfSpeech(): List<String> = senses.asSequence().mapNotNull(WordSense::normalizedOrNull)
        .map { it.partOfSpeech }.filter(String::isNotEmpty).distinct().toList().ifEmpty { pos }

    fun effectiveSenses(): List<WordSense> {
        val grouped = senses.mergeByPartOfSpeech()
        if (grouped.isNotEmpty()) return grouped
        // Only a single legacy part of speech has an unambiguous ownership of all flat definitions.
        val only = pos.singleOrNull() ?: return emptyList()
        return listOf(WordSense(only, definitions)).mergeByPartOfSpeech()
    }
}

data class WordSense(
    val partOfSpeech: String = "",
    val definitions: List<String> = emptyList(),
    val formNote: String = "",
) {
    internal fun normalizedOrNull(): WordSense? {
        val unique = definitions.asSequence().map(String::trim).filter(String::isNotEmpty).distinct().toList()
        return if (unique.isEmpty()) null else WordSense(partOfSpeech.trim(), unique, formNote.trim())
    }
}

private val labelSpacing = Regex("\\s+")

internal fun Iterable<WordSense>.mergeByPartOfSpeech(): List<WordSense> {
    val buckets = asSequence().mapNotNull(WordSense::normalizedOrNull)
        .groupBy { labelSpacing.replace(it.partOfSpeech, " ").lowercase(Locale.ROOT) }
    return buckets.values.map { senses ->
        val meanings = linkedSetOf<String>()
        val notes = linkedSetOf<String>()
        for (entry in senses) {
            meanings.addAll(entry.definitions)
            if (entry.formNote.isNotEmpty()) notes += entry.formNote
        }
        WordSense(labelSpacing.replace(senses.first().partOfSpeech, " "), meanings.toList(), notes.joinToString("；"))
    }
}

data class ExamplePair(val src: String, val dst: String)
data class TestResult(
    val success: Boolean, val message: String, val models: List<String> = emptyList(), val balance: ConnectionBalance? = null,
)
class TranslationException(message: String, cause: Throwable? = null) : RuntimeException(message, cause)
