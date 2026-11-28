package dev.clickn.translate.translate

import dev.clickn.translate.data.DictionaryLookupMode
import dev.clickn.translate.data.RuntimeTranslationPromptContext
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.TranslationContextMode
import dev.clickn.translate.data.TranslatorEngine
import dev.clickn.translate.dictionary.EmptyOfflineWordDictionary
import dev.clickn.translate.dictionary.OfflineWordDictionary
import dev.clickn.translate.dictionary.supportsOnlineDictionaryLookup
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.Deferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.async

data class FloatingWordLookupOutcome(
    val word: String,
    val translation: String?,
    val wordResult: WordResult?,
    val error: Throwable?,
) {
    val hasDetails: Boolean get() = !translation.isNullOrBlank() || wordResult?.containsLookupDetails() == true
}

private fun WordResult.containsLookupDetails(): Boolean = !isEmpty() || !fallbackTranslation.isNullOrBlank()

internal fun Settings.forFloatingEnglishWordLookup(): Settings = copy(
    sourceLang = "en",
    translationContextMode = TranslationContextMode.FAST_PER_SEGMENT,
    runtimeTranslationContext = "",
    runtimeTranslationPromptContext = RuntimeTranslationPromptContext(),
    runtimeTranslationVisualContext = null,
)

internal class FloatingWordLookupCoordinator(
    private val translator: Translator,
    private val lookupScope: CoroutineScope = CoroutineScope(SupervisorJob() + Dispatchers.IO),
    private val offlineDictionary: OfflineWordDictionary = EmptyOfflineWordDictionary,
    private val nowMs: () -> Long = System::currentTimeMillis,
) {
    private data class Request(
        val term: String,
        val full: Boolean,
        val target: String,
        val engine: TranslatorEngine,
        val baseUrl: String,
        val model: String,
        val anthropicUrl: String,
        val anthropicModel: String,
    )

    private data class Hit(val result: FloatingWordLookupOutcome, val savedAt: Long)
    private val monitor = Any()
    private val recent = LinkedHashMap<Request, Hit>(MAX_CACHE_ENTRIES, 0.75f, true)
    private val pending = mutableMapOf<Request, Deferred<FloatingWordLookupOutcome>>()

    suspend fun execute(word: String, settings: Settings): FloatingWordLookupOutcome = lookup(word, settings, full = false)
    suspend fun executeFull(word: String, settings: Settings): FloatingWordLookupOutcome = lookup(word, settings, full = true)

    private suspend fun lookup(word: String, settings: Settings, full: Boolean): FloatingWordLookupOutcome {
        val isolated = settings.forFloatingEnglishWordLookup()
        if (isolated.dictionaryLookupMode == DictionaryLookupMode.OFFLINE) {
            return outcome(word) { offlineDictionary.lookup(word, isolated.sourceLang) }
        }
        if (!supportsOnlineDictionaryLookup(isolated.translatorEngine)) {
            return FloatingWordLookupOutcome(word, null, null, OnlineDictionaryUnavailableException(isolated.translatorEngine.name))
        }

        val key = Request(word.trim().lowercase(), full, isolated.targetLang, isolated.translatorEngine,
            isolated.baseUrl.trimEnd('/'), isolated.model, isolated.anthropicBaseUrl.trimEnd('/'), isolated.anthropicModel)
        val request = synchronized(monitor) {
            recent[key]?.let { hit ->
                if (nowMs() - hit.savedAt <= CACHE_TTL_MS) return hit.result
                recent.remove(key)
            }
            pending[key] ?: lookupScope.async(start = CoroutineStart.LAZY) {
                val value = outcome(word) {
                    if (full) translator.translateWord(word, isolated) else translator.translateWordCompact(word, isolated)
                }
                if (value.hasDetails) synchronized(monitor) {
                    recent[key] = Hit(value, nowMs())
                    if (recent.size > MAX_CACHE_ENTRIES) recent.remove(recent.entries.first().key)
                }
                value
            }.also { task ->
                pending[key] = task
                task.invokeOnCompletion {
                    synchronized(monitor) { if (pending[key] === task) pending.remove(key) }
                }
            }
        }
        return request.await()
    }

    private suspend fun outcome(word: String, fetch: suspend () -> WordResult?): FloatingWordLookupOutcome {
        return try {
            val details = fetch()?.takeIf(WordResult::containsLookupDetails)
            val translation = details?.effectiveDefinitions()?.asSequence()?.map(String::trim)?.filter(String::isNotEmpty)
                ?.distinct()?.joinToString("、")?.takeIf(String::isNotEmpty)
                ?: details?.fallbackTranslation
            FloatingWordLookupOutcome(word, translation, details, null)
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (failure: Exception) {
            FloatingWordLookupOutcome(word, null, null, failure)
        }
    }

    private companion object {
        const val MAX_CACHE_ENTRIES = 24
        const val CACHE_TTL_MS = 10 * 60 * 1000L
    }
}

internal class OnlineDictionaryUnavailableException(engine: String) :
    IllegalStateException("Online dictionary lookup is unavailable for $engine")
