package dev.clickn.translate.ui

import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.TranslationSelectionSnapshot
import dev.clickn.translate.history.TextHistoryEntry
import dev.clickn.translate.translate.TranslationFailureDescriptor
import dev.clickn.translate.translate.describeTranslationFailure
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.Job
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

data class MobileTranslationState(val busy: Boolean = false, val result: String = "", val error: TranslationFailureDescriptor? = null)

/** Owns the text workspace, not the model downloads or other translation modes. */
internal class MobileTextTranslation(
    private val scope: CoroutineScope,
    private val readSelection: suspend () -> TranslationSelectionSnapshot,
    private val translateText: suspend (String, Settings) -> String?,
    private val historyGeneration: suspend () -> Long,
    private val saveHistory: suspend (TextHistoryEntry, Long) -> Boolean,
    private val historyUnavailable: () -> Unit,
) {
    private val mutableState = MutableStateFlow(MobileTranslationState())
    val state = mutableState.asStateFlow()
    private var request = 0L
    private var job: Job? = null
    private var selected: TranslationSelectionSnapshot? = null

    /** Called before the newly selected route is published to the workspace. */
    fun onSelectionChanged(current: TranslationSelectionSnapshot) {
        val expected = selected ?: return
        if (current.revision >= expected.revision && !expected.matches(current.settings, current.revision)) reset()
    }

    fun translate(source: String, expected: TranslationSelectionSnapshot) {
        if (source.isBlank()) return
        if (!setupLanguagePairReady(expected.settings)) {
            reset()
            return
        }
        val id = ++request
        job?.cancel()
        selected = expected
        mutableState.value = MobileTranslationState(busy = true)
        val operation = scope.launch(start = CoroutineStart.LAZY) {
            try {
                val history = try {
                    historyGeneration()
                } catch (cancelled: CancellationException) {
                    throw cancelled
                } catch (_: Exception) {
                    if (id == request) historyUnavailable()
                    null
                }
                currentCoroutineContext().ensureActive()
                // Opening Room can suspend long enough for an online route to be
                // replaced by an offline one. Check the store just before dispatch.
                val current = readSelection()
                currentCoroutineContext().ensureActive()
                if (!accepts(id, expected, current)) return@launch
                val settings = current.settings
                val response = try {
                    Result.success(translateText(source, settings).orEmpty())
                } catch (cancelled: CancellationException) {
                    throw cancelled
                } catch (error: Exception) {
                    Result.failure(error)
                }
                currentCoroutineContext().ensureActive()
                if (id != request) return@launch
                // A committed selection can precede delivery of the UI flow.
                // Neither a late response nor its error should be published for it.
                if (!accepts(id, expected, readSelection())) return@launch
                val result = response.getOrThrow()
                check(result.isNotBlank()) { "Empty translation" }
                if (history != null) {
                    try {
                        saveHistory(TextHistoryEntry(createdAtMs = System.currentTimeMillis(),
                            source = source, translated = result, from = settings.sourceLang,
                            to = settings.targetLang, provider = settings.translatorEngine.name), history)
                    } catch (cancelled: CancellationException) {
                        throw cancelled
                    } catch (_: Exception) {
                        if (id == request) historyUnavailable()
                    }
                    // The write can also outlive the displayed language pair.
                    currentCoroutineContext().ensureActive()
                    if (!accepts(id, expected, readSelection())) return@launch
                }
                currentCoroutineContext().ensureActive()
                if (id == request) mutableState.value = MobileTranslationState(result = result)
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (error: Exception) {
                if (id == request) mutableState.value = MobileTranslationState(error = describeTranslationFailure(error))
            } finally {
                if (id == request) {
                    job = null
                    mutableState.value = mutableState.value.copy(busy = false)
                }
            }
        }
        job = operation
        operation.start()
    }

    private fun accepts(id: Long, expected: TranslationSelectionSnapshot, current: TranslationSelectionSnapshot): Boolean {
        if (id != request) return false
        if (expected.matches(current.settings, current.revision)) return true
        reset()
        return false
    }

    fun reset() {
        ++request
        job?.cancel()
        job = null
        selected = null
        mutableState.value = MobileTranslationState()
    }
}
