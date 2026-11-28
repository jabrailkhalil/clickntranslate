package dev.clickn.translate.translate

import dev.clickn.translate.data.Settings
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.flow.catch
import kotlinx.coroutines.withContext

internal data class WordSelectTranslationOutcome(
    val translation: String?,
    val wordResult: WordResult?,
    val translationError: Throwable?,
    val dictionaryError: Throwable?,
    val chunkCount: Int,
    val firstChunkLatencyMs: Long?,
)

internal enum class WordSelectTranslationStage {
    PRIMARY_STARTED, FIRST_PARTIAL_VISIBLE, PRIMARY_FINISHED, DICTIONARY_STARTED, DICTIONARY_FINISHED,
}

internal class WordSelectTranslationCoordinator(
    private val translator: Translator,
    private val nowMs: () -> Long = { System.nanoTime() / 1_000_000 },
) {
    suspend fun execute(
        source: String,
        settings: Settings,
        dictionaryTerm: String?,
        onPartialTranslation: suspend (String) -> Unit,
        onWordResult: suspend (WordResult) -> Unit,
        onStage: (WordSelectTranslationStage) -> Unit = {},
    ): WordSelectTranslationOutcome {
        val request = currentCoroutineContext()
        request.ensureActive()
        val started = nowMs()
        var dictionaryError: Throwable? = null
        if (!dictionaryTerm.isNullOrBlank()) {
            onStage(WordSelectTranslationStage.DICTIONARY_STARTED)
            try {
                val word = try {
                    withContext(Dispatchers.IO) { translator.translateWord(dictionaryTerm, settings) }
                } catch (cancel: CancellationException) {
                    throw cancel
                } catch (failure: Exception) {
                    dictionaryError = failure
                    null
                }
                request.ensureActive()
                if (word != null && !word.isEmpty()) {
                    onWordResult(word)
                    request.ensureActive()
                    return WordSelectTranslationOutcome(null, word, null, null, 0, null)
                }
            } finally {
                onStage(WordSelectTranslationStage.DICTIONARY_FINISHED)
            }
        }

        var latest: String? = null
        var firstMs: Long? = null
        var count = 0
        var translationError: Throwable? = null
        suspend fun publish(value: String?) {
            request.ensureActive()
            if (value.isNullOrBlank()) return
            if (count == 0) firstMs = (nowMs() - started).coerceAtLeast(0)
            onPartialTranslation(value)
            request.ensureActive()
            latest = value
            if (++count == 1) onStage(WordSelectTranslationStage.FIRST_PARTIAL_VISIBLE)
        }

        request.ensureActive()
        onStage(WordSelectTranslationStage.PRIMARY_STARTED)
        try {
            if (settings.streamingTranslate) {
                val stream = try {
                    translator.translateStream(source, settings)
                } catch (cancel: CancellationException) {
                    throw cancel
                } catch (failure: Exception) {
                    translationError = failure
                    null
                }
                stream?.catch { failure ->
                    if (failure !is Exception || failure is CancellationException) throw failure
                    request.ensureActive()
                    translationError = failure
                }?.collect(::publish)
            } else {
                val text = try {
                    translator.translate(source, settings)
                } catch (cancel: CancellationException) {
                    throw cancel
                } catch (failure: Exception) {
                    translationError = failure
                    null
                }
                publish(text)
            }
        } finally {
            onStage(WordSelectTranslationStage.PRIMARY_FINISHED)
        }
        request.ensureActive()
        return WordSelectTranslationOutcome(latest, null, translationError, dictionaryError, count, firstMs)
    }
}
